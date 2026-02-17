import datetime

from .models import PageCacheModel


def get_page(url: str):
    page = PageCacheModel.get_or_none(PageCacheModel.url == url)
    if page is None:
        return None
    return page.html, page.loaded


def add_page(url: str, html: str):
    now = datetime.datetime.now()
    (
        PageCacheModel.insert(url=url, html=html, loaded=now)
        .on_conflict(
            conflict_target=[PageCacheModel.url],
            update={PageCacheModel.html: html, PageCacheModel.loaded: now},
        )
        .execute()
    )


def delete_page(url: str):
    PageCacheModel.delete().where(PageCacheModel.url == url).execute()
