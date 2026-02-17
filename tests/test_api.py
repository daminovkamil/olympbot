import datetime
from types import SimpleNamespace

import botdb.flask


def test_health_endpoint():
    app = botdb.flask.create_app()
    client = app.test_client()

    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_events_and_current_endpoints(monkeypatch):
    fake_events = [
        SimpleNamespace(
            id=1,
            event_id=101,
            activity_id=10,
            name="Тур 1",
            first_date=datetime.date(2026, 2, 10),
            second_date=None,
        )
    ]

    monkeypatch.setattr(botdb.flask.events, "all_events", lambda: fake_events)
    monkeypatch.setattr(botdb.flask.events, "current_events", lambda date: fake_events)

    app = botdb.flask.create_app()
    client = app.test_client()

    response = client.get("/events")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload[0]["event_id"] == 101
    assert payload[0]["first_date"] == "2026-02-10"

    response = client.get("/events/current?date=2026-02-09")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload[0]["activity_id"] == 10


def test_current_endpoint_bad_date():
    app = botdb.flask.create_app()
    client = app.test_client()

    response = client.get("/events/current?date=09-02-2026")
    assert response.status_code == 400
