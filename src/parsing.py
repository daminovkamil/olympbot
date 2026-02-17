"""Парсинг страниц olimpiada.ru и конвертация HTML в Telegram MarkdownV2."""

import asyncio
import datetime
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Optional, Set

import aiohttp
import markdownify
from aiogram.utils.formatting import Bold, Text
from bs4 import BeautifulSoup

import botdb.events
import botdb.pages
import sitedb.queries

CACHE_TTL_DAYS = int(os.getenv("OLIMPBOT_CACHE_TTL_DAYS", "4"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("OLIMPBOT_HTTP_TIMEOUT_SECONDS", "20"))
MIN_REQUEST_INTERVAL_SECONDS = float(
    os.getenv("OLIMPBOT_REQUEST_MIN_INTERVAL_SECONDS", "1.2")
)

PAGE_CACHE_TTL = datetime.timedelta(days=CACHE_TTL_DAYS)
NEWS_LINK_RE = re.compile(r"^/news/(\d+)/?$")


class MyConverter(markdownify.MarkdownConverter):
    def escape(self, text):
        if not text.strip():
            return ""
        return Text(text).as_markdown()

    def convert_a(self, el, text, convert_as_inline):
        prefix, suffix, text = markdownify.chomp(text)
        if not text:
            return ""
        href = el.get("href")
        if href and href[0] == "/":
            href = "https://olimpiada.ru" + href
        title = el.get("title")
        if (
            self.options["autolinks"]
            and text.replace(r"\_", "_") == href
            and not title
            and not self.options["default_title"]
        ):
            return "<%s>" % href
        if self.options["default_title"] and not title:
            title = href
        title_part = ' "%s"' % title.replace('"', r"\"") if title else ""
        return "%s[%s](%s%s)%s" % (prefix, text, href, title_part, suffix) if href else text

    def convert_hn(self, *args, **kwargs):
        return ""

    def convert_hr(self, *args, **kwargs):
        return ""

    def convert_li(self, el, text, convert_as_inline):
        parent = el.parent
        if parent is not None and parent.name == "ol":
            start = int(parent.get("start", 1))
            bullet = "*%s\\.*" % (start + parent.index(el))
        else:
            depth = -1
            while el:
                if el.name == "ul":
                    depth += 1
                el = el.parent
            bullets = self.options["bullets"]
            bullet = bullets[depth % len(bullets)]
        return "%s %s\n" % (bullet, (text or "").strip())

    def convert_img(self, el, text, convert_as_inline):
        alt = el.attrs.get("alt") or "Изображение"
        src = el.attrs.get("src") or ""
        title = el.attrs.get("title") or ""
        title_part = ' "%s"' % title.replace('"', r"\"") if title else ""
        if convert_as_inline and el.parent.name not in self.options["keep_inline_images_in"]:
            return alt
        return "[%s](%s%s)" % (alt, src, title_part)

    def convert_table(self, *args, **kwargs):
        return Bold(
            "В данном месте должна быть таблица, но показ таблиц не поддерживается. "
            "Для просмотра таблицы, перейдите на страницу данного поста.\n\n"
        ).as_markdown()

    def convert_td(self, *args, **kwargs):
        return ""

    def convert_th(self, *args, **kwargs):
        return ""

    def convert_tr(self, *args, **kwargs):
        return ""


def md(html, **options):
    html = html.replace("\xa0", " ")
    return MyConverter(**options, bullets=["•", "‣", "•"]).convert(html)


class RequestLimiter:
    def __init__(self, min_interval_seconds: float):
        self._min_interval = max(0.0, min_interval_seconds)
        self._next_allowed_time = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        if self._min_interval == 0:
            return

        async with self._lock:
            now = time.monotonic()
            delay = max(0.0, self._next_allowed_time - now)
            self._next_allowed_time = max(self._next_allowed_time, now) + self._min_interval

        if delay > 0:
            await asyncio.sleep(delay)


_session: Optional[aiohttp.ClientSession] = None
_session_lock = asyncio.Lock()
_request_limiter = RequestLimiter(MIN_REQUEST_INTERVAL_SECONDS)
_url_locks: dict[str, asyncio.Lock] = {}
_url_locks_guard = asyncio.Lock()


async def _get_session() -> aiohttp.ClientSession:
    global _session
    if _session is not None and not _session.closed:
        return _session

    async with _session_lock:
        if _session is None or _session.closed:
            timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
            _session = aiohttp.ClientSession(timeout=timeout)

    return _session


async def _get_url_lock(url: str) -> asyncio.Lock:
    async with _url_locks_guard:
        lock = _url_locks.get(url)
        if lock is None:
            lock = asyncio.Lock()
            _url_locks[url] = lock
        return lock


def _get_cached_page(url: str) -> Optional[str]:
    stale_before = datetime.datetime.now() - PAGE_CACHE_TTL
    cached = botdb.pages.get_page(url)
    if cached is None:
        return None

    page_html, loaded = cached
    if loaded < stale_before:
        botdb.pages.delete_page(url)
        return None

    return page_html


async def get_page(url: str) -> Optional[str]:
    cached = _get_cached_page(url)
    if cached is not None:
        return cached

    url_lock = await _get_url_lock(url)

    async with url_lock:
        cached = _get_cached_page(url)
        if cached is not None:
            return cached

        await _request_limiter.wait()

        try:
            session = await _get_session()
            async with session.get(url) as response:
                if not response.ok:
                    return None

                text = await response.text()
                if "ddos" in text.lower():
                    logging.info("DDoS protection detected for %s", url)
                    return None

                botdb.pages.add_page(url, text)
                return text
        except Exception as error:
            logging.error("Request failed for %s: %s", url, error)
            return None


async def close_http_session() -> None:
    global _session
    if _session is None:
        return
    if not _session.closed:
        await _session.close()
    _session = None


async def reset_runtime_state() -> None:
    """Используется в тестах для сброса глобального runtime-состояния."""
    global _url_locks
    await close_http_session()
    async with _url_locks_guard:
        _url_locks = {}


@dataclass
class Post:
    id: int
    title: str
    text: str
    activities: Set[int] = field(default_factory=set)
    subjects: Set[int] = field(default_factory=set)

    def short_text(self) -> str:
        return "[%s](https://olimpiada.ru/news/%s)" % (self.title, self.id)

    def full_text(self) -> str:
        result = "*%s*" % self.title

        if self.text.strip():
            result += "\n\n"
            result += self.text.strip()

        if self.subjects:
            subject_name_by_id = sitedb.queries.get_subject_name_by_id()
            hashtags = []
            for subject_id in sorted(self.subjects):
                subject_name = subject_name_by_id.get(subject_id)
                if subject_name:
                    hashtags.append(Text("#%s" % subject_name.replace(" ", "")).as_markdown())
            if hashtags:
                result += "\n\n" + " ".join(hashtags)

        return result.strip()


def _parse_activity_id(href: str) -> Optional[int]:
    if not href.startswith("/activity/"):
        return None
    raw_id = href[len("/activity/") :].split("/")[0]
    if not raw_id.isdigit():
        return None
    return int(raw_id)


async def get_post(post_id: int) -> Optional[Post]:
    """Получает данные по новости с olimpiada.ru."""

    url = "https://olimpiada.ru/news/%s/" % post_id
    page_html = await get_page(url)
    if page_html is None:
        return None

    soup = BeautifulSoup(page_html, "lxml")

    left_part = soup.find("div", class_="news_left")
    right_part = soup.find("div", class_="news_right")
    subject_tags = soup.find("div", class_="subject_tags")
    head_part = soup.find("h1", class_="headline")

    if left_part is None or head_part is None:
        return None

    title = md(head_part.get_text())
    full_text = left_part.find("div", class_="full_text")
    text = md(str(full_text)) if full_text is not None else ""

    subjects: Set[int] = set()
    subjects_id_by_name = sitedb.queries.get_subjects_id_by_name()
    if subject_tags is not None:
        for subject_tag in subject_tags.find_all("span", class_="subject_tag"):
            subject_name = subject_tag.get_text(strip=True).lstrip("#")
            subject_id = subjects_id_by_name.get(subject_name)
            if subject_id is not None:
                subjects.add(subject_id)

    activities: Set[int] = set()
    activity_data = sitedb.queries.get_activity_data()
    if right_part is not None:
        for olimp_for_news in right_part.find_all("div", class_="olimp_for_news"):
            link = olimp_for_news.find("a")
            if link is None:
                continue

            href = link.get("href", "")
            activity_id = _parse_activity_id(href)
            if activity_id is None or activity_id not in activity_data:
                continue

            data = activity_data[activity_id]
            if data.get("top_level"):
                for child_id in data.get("children", []):
                    if isinstance(child_id, int):
                        activities.add(child_id)
            else:
                activities.add(activity_id)

    return Post(post_id, title, text, activities, subjects)


async def latest_news_post_id() -> Optional[int]:
    page_html = await get_page("https://olimpiada.ru/news")
    if page_html is None:
        return None

    soup = BeautifulSoup(page_html, "lxml")
    ids = []
    for link in soup.find_all("a", href=True):
        href = link.get("href", "").split("?", maxsplit=1)[0]
        match = NEWS_LINK_RE.match(href)
        if match:
            ids.append(int(match.group(1)))

    if not ids:
        return None

    return max(ids)


MONTH_MAP = {
    "янв": 1,
    "фев": 2,
    "мар": 3,
    "апр": 4,
    "май": 5,
    "мая": 5,
    "июн": 6,
    "июл": 7,
    "авг": 8,
    "сен": 9,
    "окт": 10,
    "ноя": 11,
    "дек": 12,
}


def day_and_month(day: int, month: int, *, today: Optional[datetime.date] = None) -> datetime.date:
    if today is None:
        today = datetime.date.today()

    year = today.year
    candidate = datetime.date(year, month, day)
    if candidate < today:
        candidate = datetime.date(year + 1, month, day)
    return candidate


def _parse_month(value: str) -> int:
    month_key = value.strip().lower().rstrip(".")
    if month_key not in MONTH_MAP:
        raise ValueError(f"Unknown month: {value}")
    return MONTH_MAP[month_key]


def get_date(
    date_string: str,
    *,
    today: Optional[datetime.date] = None,
) -> tuple[Optional[datetime.date], Optional[datetime.date]]:
    normalized = date_string.replace("\xa0", " ").strip()

    if normalized.startswith("До "):
        _, day_raw, month_raw = normalized.split()
        day = int(day_raw)
        month = _parse_month(month_raw)
        return None, day_and_month(day, month, today=today)

    if "..." not in normalized:
        day_raw, month_raw = normalized.split()
        day = int(day_raw)
        month = _parse_month(month_raw)
        return day_and_month(day, month, today=today), None

    left, right = normalized.split("...", maxsplit=1)
    day2_raw, month2_raw = right.split()
    day2 = int(day2_raw)
    month2 = _parse_month(month2_raw)

    if " " in left:
        day1_raw, month1_raw = left.split()
        month1 = _parse_month(month1_raw)
    else:
        day1_raw = left
        month1 = month2

    day1 = int(day1_raw)

    return (
        day_and_month(day1, month1, today=today),
        day_and_month(day2, month2, today=today),
    )


async def activity_events(activity_id: int) -> list[botdb.events.Event]:
    url = f"https://olimpiada.ru/activity/{activity_id}"
    page = await get_page(url)
    if page is None:
        return []

    soup = BeautifulSoup(page, "lxml")
    table = soup.find("table", class_="events_for_activity")
    if table is None:
        return []

    result = []
    prefix = f"/activity/{activity_id}/events/"

    for item in table.find_all("tr", class_="notgreyclass"):
        link = item.find("a")
        if link is None:
            continue

        href = link.get("href", "")
        if not href.startswith(prefix):
            continue

        raw_event_id = href[len(prefix) :].split("/")[0]
        if not raw_event_id.isdigit():
            continue

        event_name_node = item.find("div", class_="event_name")
        if event_name_node is None:
            continue
        event_name = event_name_node.get_text(strip=True)

        date_cells = item.find_all("td")
        if len(date_cells) < 2:
            continue
        date_anchor = date_cells[1].find("a")
        if date_anchor is None:
            continue

        date_string = date_anchor.get_text(strip=True)
        if date_string == "Отменено":
            first_date, second_date = datetime.date.today(), datetime.date.today()
        else:
            first_date, second_date = get_date(date_string)

        result.append(
            botdb.events.Event(
                event_id=int(raw_event_id),
                activity_id=activity_id,
                name=event_name,
                first_date=first_date,
                second_date=second_date,
            )
        )

    return result
