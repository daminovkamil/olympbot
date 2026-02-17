import datetime

import parsing


def test_day_and_month_rolls_to_next_year():
    today = datetime.date(2026, 12, 31)
    assert parsing.day_and_month(1, 1, today=today) == datetime.date(2027, 1, 1)


def test_get_date_single_day():
    today = datetime.date(2026, 2, 1)
    first_date, second_date = parsing.get_date("10\xa0фев", today=today)
    assert first_date == datetime.date(2026, 2, 10)
    assert second_date is None


def test_get_date_range_with_shared_month():
    today = datetime.date(2026, 2, 1)
    first_date, second_date = parsing.get_date("3...10\xa0мар", today=today)
    assert first_date == datetime.date(2026, 3, 3)
    assert second_date == datetime.date(2026, 3, 10)


def test_get_date_deadline():
    today = datetime.date(2026, 2, 1)
    first_date, second_date = parsing.get_date("До\xa015\xa0мар", today=today)
    assert first_date is None
    assert second_date == datetime.date(2026, 3, 15)
