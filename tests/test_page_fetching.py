import asyncio
import datetime

import parsing


async def test_get_page_uses_db_cache(monkeypatch):
    loaded = datetime.datetime.now()
    monkeypatch.setattr(parsing.botdb.pages, "get_page", lambda url: ("cached page", loaded))
    monkeypatch.setattr(parsing.botdb.pages, "delete_page", lambda url: None)

    called = False

    async def fake_get_session():
        nonlocal called
        called = True
        raise AssertionError("HTTP session should not be requested when cache is fresh")

    monkeypatch.setattr(parsing, "_get_session", fake_get_session)

    page = await parsing.get_page("https://olimpiada.ru/news/1")
    assert page == "cached page"
    assert called is False


async def test_get_page_deduplicates_concurrent_requests(monkeypatch):
    await parsing.reset_runtime_state()

    storage = {}

    def fake_get_page(url):
        return storage.get(url)

    def fake_add_page(url, html):
        storage[url] = (html, datetime.datetime.now())

    monkeypatch.setattr(parsing.botdb.pages, "get_page", fake_get_page)
    monkeypatch.setattr(parsing.botdb.pages, "add_page", fake_add_page)
    monkeypatch.setattr(parsing.botdb.pages, "delete_page", lambda url: storage.pop(url, None))

    class DummyLimiter:
        def __init__(self):
            self.calls = 0

        async def wait(self):
            self.calls += 1

    limiter = DummyLimiter()
    monkeypatch.setattr(parsing, "_request_limiter", limiter)

    class FakeResponse:
        ok = True

        async def text(self):
            await asyncio.sleep(0.01)
            return "<html>ok</html>"

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class FakeSession:
        def __init__(self):
            self.calls = 0

        def get(self, url):
            self.calls += 1
            return FakeResponse()

    fake_session = FakeSession()

    async def fake_get_session():
        return fake_session

    monkeypatch.setattr(parsing, "_get_session", fake_get_session)

    url = "https://olimpiada.ru/news/999"
    pages = await asyncio.gather(*[parsing.get_page(url) for _ in range(5)])

    assert pages == ["<html>ok</html>"] * 5
    assert fake_session.calls == 1
    assert limiter.calls == 1
