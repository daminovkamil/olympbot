import datetime

import botdb.events
import botdb.models


def test_event_dates_with_start_and_end(monkeypatch):
    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 2, 1)

    monkeypatch.setattr(botdb.models.datetime, "date", FakeDate)

    event = botdb.events.Event(
        event_id=1,
        activity_id=1,
        name="Тур",
        first_date=FakeDate(2026, 2, 10),
        second_date=FakeDate(2026, 2, 25),
    )

    assert event.dates() == [
        FakeDate(2026, 2, 3),
        FakeDate(2026, 2, 7),
        FakeDate(2026, 2, 9),
        FakeDate(2026, 2, 18),
        FakeDate(2026, 2, 22),
        FakeDate(2026, 2, 24),
    ]


def test_event_dates_for_deadline_only(monkeypatch):
    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 2, 1)

    monkeypatch.setattr(botdb.models.datetime, "date", FakeDate)

    event = botdb.events.Event(
        event_id=1,
        activity_id=1,
        name="Регистрация",
        first_date=None,
        second_date=FakeDate(2026, 2, 20),
    )

    assert event.dates() == [
        FakeDate(2026, 2, 13),
        FakeDate(2026, 2, 17),
        FakeDate(2026, 2, 19),
    ]
