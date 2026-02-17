import asyncio
import datetime
import logging
import sys
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.client.bot import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, ErrorEvent, Message
from aiogram.types.web_app_info import WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

import botdb.events
import botdb.last_post
import botdb.models
import config
import messages
import parsing
import sitedb.queries

NEWS_IDLE_SLEEP_SECONDS = 3600
EVENTS_SEND_SLEEP_SECONDS = 3600 * 3
EVENTS_COLLECT_SLEEP_SECONDS = 3600 * 5
SEND_CONCURRENCY = 20
COLLECT_EVENTS_CONCURRENCY = 5

bot = Bot(
    token=config.bot_token,
    default=DefaultBotProperties(
        parse_mode=ParseMode.MARKDOWN_V2,
        link_preview_is_disabled=True,
    ),
)
dp = Dispatcher()


class ViewFullText(CallbackData, prefix="full_text"):
    post_id: int


class ViewShortText(CallbackData, prefix="short_text"):
    post_id: int


async def try_send(*args, **kwargs) -> None:
    try:
        await bot.send_message(*args, **kwargs)
    except Exception as error:
        logging.debug("send_message failed: %s", error)


async def ping_admin(text: str = "Советую посмотреть логи) У кого-то что-то сломалось") -> None:
    try:
        await bot.send_message(config.admin_id, text=text)
    except Exception as error:
        logging.error("Failed to ping admin: %s", error)


def _task_done_callback(task: asyncio.Task, task_label: str) -> None:
    if task.cancelled():
        return

    error = task.exception()
    if error is None:
        return

    logging.error(
        "Task %s failed: %s",
        task_label,
        error,
        exc_info=(type(error), error, error.__traceback__),
    )
    try:
        asyncio.get_running_loop().create_task(
            ping_admin(f"Ошибка в задаче {task_label}: {error}")
        )
    except RuntimeError:
        pass


def create_safe_task(coro, *, name: str) -> asyncio.Task:
    task = asyncio.create_task(coro, name=name)
    task.add_done_callback(lambda done, task_label=name: _task_done_callback(done, task_label))
    return task


def _post_message(post: parsing.Post, *, full: bool):
    keyboard = InlineKeyboardBuilder()

    if full:
        keyboard.button(
            text=messages.BUTTON_HIDE_TEXT_PT,
            callback_data=ViewShortText(post_id=post.id),
        )
    elif post.text.strip() and len(post.full_text()) < 4000:
        keyboard.button(
            text=messages.BUTTON_SHOW_TEXT_PT,
            callback_data=ViewFullText(post_id=post.id),
        )

    keyboard.button(
        text=messages.BUTTON_POST_PAGE_PT,
        web_app=WebAppInfo(url="https://olimpiada.ru/news/%s" % post.id),
    )

    keyboard.adjust(2)
    return (post.full_text() if full else post.short_text()), keyboard.as_markup()


def _loading_markup(post_id: int, *, to_full: bool):
    keyboard = InlineKeyboardBuilder()
    keyboard.button(
        text=messages.BUTTON_DOWNLOAD_PT,
        callback_data=(ViewShortText(post_id=post_id) if to_full else ViewFullText(post_id=post_id)),
    )
    return keyboard.as_markup()


async def _load_post_message(post_id: int, *, full: bool):
    post = await parsing.get_post(post_id)
    if post is None:
        return None, None
    return _post_message(post, full=full)


async def _handle_post_toggle(query: CallbackQuery, *, post_id: int, full: bool) -> None:
    if query.message is None:
        await query.answer(messages.ERROR_TRY_AGAIN_PT)
        return

    previous_markup = query.message.reply_markup
    await query.message.edit_reply_markup(reply_markup=_loading_markup(post_id, to_full=full))

    text, markup = await _load_post_message(post_id, full=full)
    if text is None:
        await query.answer(messages.ERROR_TRY_AGAIN_PT)
        await query.message.edit_reply_markup(reply_markup=previous_markup)
        return

    await query.message.edit_text(text=text, reply_markup=markup)


async def _broadcast_message(user_ids: list[int], *, text: str, reply_markup=None) -> None:
    if not user_ids:
        return

    semaphore = asyncio.Semaphore(SEND_CONCURRENCY)

    async def _send_one(user_id: int) -> None:
        async with semaphore:
            await try_send(user_id, text=text, reply_markup=reply_markup)

    tasks = [asyncio.create_task(_send_one(user_id), name=f"send_user_{user_id}") for user_id in user_ids]
    await asyncio.gather(*tasks, return_exceptions=True)


async def _has_future_posts(post_id: int, lookahead: int = 5) -> bool:
    for delta in range(1, lookahead + 1):
        if await parsing.get_post(post_id + delta) is not None:
            return True
    return False


@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(messages.CMD_START_1_MD)
    await message.answer(messages.CMD_START_2_MD)


@dp.error(F.update.message.as_("message"))
async def message_error_handler(event: ErrorEvent, message: Message):
    logging.critical("Critical error caused by %s", event.exception, exc_info=True)
    await message.answer(messages.ERROR_MESSAGE_MD)


@dp.error(F.update.callback_query.as_("query"))
async def query_error_handler(event: ErrorEvent, query: CallbackQuery):
    logging.critical("Critical error caused by %s", event.exception, exc_info=True)
    await query.answer(messages.ERROR_MESSAGE_PT, cache_time=20)


@dp.callback_query(ViewFullText.filter())
async def query_full_text(query: CallbackQuery, callback_data: ViewFullText):
    await _handle_post_toggle(query, post_id=callback_data.post_id, full=True)


@dp.callback_query(ViewShortText.filter())
async def query_short_text(query: CallbackQuery, callback_data: ViewShortText):
    await _handle_post_toggle(query, post_id=callback_data.post_id, full=False)


async def news():
    last_post_id: Optional[int] = botdb.last_post.get()
    if last_post_id is None:
        latest_id = await parsing.latest_news_post_id()
        if latest_id is None:
            await ping_admin("Не удалось инициализировать last_post из ленты новостей")
            latest_id = 0
        last_post_id = latest_id
        botdb.last_post.put(last_post_id)
        logging.info("Initialized last_post with id=%s", last_post_id)

    while True:
        next_post_id = last_post_id + 1
        try:
            post = await parsing.get_post(next_post_id)
            if post is None:
                if await _has_future_posts(next_post_id):
                    last_post_id = next_post_id
                    botdb.last_post.update(last_post_id)
                    continue

                await asyncio.sleep(NEWS_IDLE_SLEEP_SECONDS)
                continue

            text, markup = _post_message(post, full=False)
            user_ids = sitedb.queries.post_filter(
                activities=list(post.activities),
                subjects=list(post.subjects),
            )

            for user_id in user_ids:
                logging.info("Sending <Post(id=%s)> to <User(id=%s)>", next_post_id, user_id)

            await _broadcast_message(user_ids, text=text, reply_markup=markup)

            last_post_id = next_post_id
            botdb.last_post.update(last_post_id)
        except Exception as error:
            await ping_admin("Ошибка в news()")
            await ping_admin(str(error))
            logging.exception(error)
            await asyncio.sleep(NEWS_IDLE_SLEEP_SECONDS)


async def sending_events():
    while True:
        try:
            if datetime.datetime.utcnow().hour < 7:
                await asyncio.sleep(3600)
                continue

            today = datetime.date.today()
            for event in botdb.events.current_events(today):
                text = messages.event_text(event)
                if text is None:
                    continue

                user_ids = sitedb.queries.event_filter(event.activity_id)
                for user_id in user_ids:
                    logging.info("Sending %s to <User(id=%s)>...", event, user_id)

                await _broadcast_message(user_ids, text=text)

            botdb.events.delete_current(today)
        except Exception as error:
            await ping_admin("Ошибка в sending_events()")
            await ping_admin(str(error))
            logging.exception(error)

        await asyncio.sleep(EVENTS_SEND_SLEEP_SECONDS)


@dp.message(Command("events"))
async def cmd_events(message: Message):
    await message.answer(messages.FUNCTION_TEMPORARILY_NOT_AVAILABLE_MD)


async def collecting_events():
    async def _sync_activity(activity_id: int, semaphore: asyncio.Semaphore) -> None:
        async with semaphore:
            logging.info("Updating events where activity_id=%s...", activity_id)
            for event in await parsing.activity_events(activity_id=activity_id):
                db_event = botdb.events.get_event(
                    event_id=event.event_id,
                    activity_id=activity_id,
                )
                if db_event is None:
                    botdb.events.save_event(event)
                    continue

                event_tup = (event.name, event.first_date, event.second_date)
                db_event_tup = (db_event.name, db_event.first_date, db_event.second_date)
                if event_tup != db_event_tup:
                    logging.info("Event %s changed. Previous is %s.", event, db_event)
                    if db_event.id is not None:
                        botdb.events.delete_event(db_event.id)
                    botdb.events.save_event(event)

    while True:
        try:
            activity_ids = list(sitedb.queries.get_activity_data().keys())
            semaphore = asyncio.Semaphore(COLLECT_EVENTS_CONCURRENCY)
            tasks = [asyncio.create_task(_sync_activity(activity_id, semaphore)) for activity_id in activity_ids]
            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for activity_id, result in zip(activity_ids, results):
                    if isinstance(result, Exception):
                        logging.error(
                            "Activity sync failed for activity_id=%s: %s",
                            activity_id,
                            result,
                            exc_info=(type(result), result, result.__traceback__),
                        )

            await asyncio.sleep(EVENTS_COLLECT_SLEEP_SECONDS)
        except Exception as error:
            await ping_admin("Ошибка в collecting_events()")
            await ping_admin(str(error))
            logging.exception(error)
            await asyncio.sleep(NEWS_IDLE_SLEEP_SECONDS)


async def main() -> None:
    background_tasks = [
        create_safe_task(news(), name="news"),
        create_safe_task(sending_events(), name="sending_events"),
        create_safe_task(collecting_events(), name="collecting_events"),
    ]
    try:
        await dp.start_polling(bot)
    finally:
        for task in background_tasks:
            task.cancel()
        await asyncio.gather(*background_tasks, return_exceptions=True)
        await parsing.close_http_session()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    botdb.models.create_tables()
    asyncio.run(main())
