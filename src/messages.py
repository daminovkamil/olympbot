from aiogram.utils.formatting import Text, Bold, TextLink
from datetime import date

import sitedb.queries

ERROR_MESSAGE_PT = "Возникла ошибка(( Обратитесь, пожалуйста, к разработчику"
ERROR_MESSAGE_MD = Text(ERROR_MESSAGE_PT).as_markdown()

ERROR_TRY_AGAIN_PT = "Не получилось( Попробуйте, пожалуйста, позже"

FUNCTION_TEMPORARILY_NOT_AVAILABLE_MD = Text("Функция временно не доступна((").as_markdown()

BUTTON_DOWNLOAD_PT = "Загрузка"
BUTTON_SHOW_TEXT_PT = "Показать текст"
BUTTON_HIDE_TEXT_PT = "Скрыть текст"
BUTTON_POST_PAGE_PT = "Страница новости"

CMD_START_1_MD = Text("Привет! 👋").as_markdown()
CMD_START_2_MD = Text("О всех возможностях бота вы можете узнать, нажав на кнопку ", Bold("«Меню»"), ".").as_markdown()

EVENTS_TURNED_OFF_MD = Text(Bold("У ваc не стоит галочка около пункта «Присылать уведомления» в настройках!"), " Если вы хотите получать уведомления, то, пожалуйста, используйте кнопку «Настройки» около клавиатуры.").as_markdown()
EVENTS_ACTIVITIES_NOT_CHOSEN_MD = Text(Bold("Вы не выбрали никаких олимпиад!"), " Если вы хотите получать уведомления, то, пожалуйста, используйте кнопку «Настройки» около клавиатуры.").as_markdown()
EVENTS_EMPTY_MD = Text("На данный момент нет никаких событий(").as_markdown()
EVENTS_YOURS_EVENTS_BELOW_MD = Text("Ниже представлены текущие события ваших избранных олимпиад").as_markdown()


WEEKDAYS = [
    "в понедельник",
    "во вторник",
    "в среду",
    "в четверг",
    "в пятницу",
    "в субботу",
    "в воскресенье",
]
WEEKDAYS_SECOND = [
    "до понедельника",
    "до вторника",
    "до среды",
    "до четверга",
    "до пятницы",
    "до субботы",
    "до воскресенья",
]


def _days_word(count: int) -> str:
    if count == 1:
        return "Завтра"
    if count == 0:
        return "Сегодня"
    if count % 10 == 1 and count % 100 != 11:
        return "Через %s день" % count
    if count % 10 in [2, 3, 4] and count % 100 not in [12, 13, 14]:
        return "Через %s дня" % count
    return "Через %s дней" % count


def event_text(event):
    activity_id = event.activity_id
    event_name = event.name or "Событие"
    event_name = event_name[0].lower() + event_name[1:]

    activity_name = sitedb.queries.get_activity_data().get(activity_id, {}).get("name", "Олимпиада")

    today = date.today()

    if event.first_date is not None and event.first_date > today:
        days = (event.first_date - today).days
        weekday = WEEKDAYS[event.first_date.weekday()]
        full_date = event.first_date.strftime("%d.%m.%Y")
        if event.second_date is None:
            return Text(
                "‼️ ",
                Bold(_days_word(days)),
                " будет ",
                event_name,
                ", точнее ",
                Bold(weekday, " ", full_date),
                ".\n\n",
                TextLink(activity_name, url="https://olimpiada.ru/activity/%s" % activity_id)
            ).as_markdown()

        return Text(
            "‼️ ",
            Bold(_days_word(days)),
            " начнется ",
            event_name,
            ", точнее ",
            Bold(weekday, " ", full_date),
            ".\n\n",
            "Будет проводиться ",
            Bold(
                WEEKDAYS_SECOND[event.second_date.weekday()],
                " ",
                event.second_date.strftime("%d.%m.%Y")
            ),
            ".\n\n",
            TextLink(activity_name, url="https://olimpiada.ru/activity/%s" % activity_id)
        ).as_markdown()

    if event.second_date is not None and event.second_date > today:
        days = (event.second_date - today).days
        weekday = WEEKDAYS[event.second_date.weekday()]
        full_date = event.second_date.strftime('%d.%m.%Y')
        return Text(
            "‼️ ",
            Bold(_days_word(days)),
            " закончится ",
            event_name,
            ", точнее ",
            Bold(weekday, " ", full_date),
            ".\n\n",
            TextLink(activity_name, url="https://olimpiada.ru/activity/%s" % activity_id)
        ).as_markdown()

    return None
