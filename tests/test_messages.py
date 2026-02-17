import datetime
from types import SimpleNamespace

import messages


def test_event_text_for_start_date(monkeypatch):
    monkeypatch.setattr(
        messages.sitedb.queries,
        "get_activity_data",
        lambda force_refresh=False: {1: {"name": "Олимпиада X"}},
    )
    monkeypatch.setattr(messages, "date", type("FakeDate", (datetime.date,), {"today": classmethod(lambda cls: cls(2026, 2, 1))}))

    event = SimpleNamespace(
        activity_id=1,
        name="Отборочный этап",
        first_date=datetime.date(2026, 2, 3),
        second_date=None,
    )

    text = messages.event_text(event)
    assert text is not None
    assert "Отборочный этап".lower() in text.lower()


def test_event_text_handles_empty_name(monkeypatch):
    monkeypatch.setattr(
        messages.sitedb.queries,
        "get_activity_data",
        lambda force_refresh=False: {1: {"name": "Олимпиада X"}},
    )
    monkeypatch.setattr(messages, "date", type("FakeDate", (datetime.date,), {"today": classmethod(lambda cls: cls(2026, 2, 1))}))

    event = SimpleNamespace(
        activity_id=1,
        name="",
        first_date=None,
        second_date=datetime.date(2026, 2, 5),
    )

    text = messages.event_text(event)
    assert text is not None
