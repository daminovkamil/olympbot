import datetime
import os

from flask import Flask, jsonify, request

from . import events
from .models import create_tables, db


def _serialize_event(event) -> dict:
    return {
        "id": event.id,
        "event_id": event.event_id,
        "activity_id": event.activity_id,
        "name": event.name,
        "first_date": event.first_date.isoformat() if event.first_date else None,
        "second_date": event.second_date.isoformat() if event.second_date else None,
    }


def _parse_date(raw: str | None) -> datetime.date:
    if not raw:
        return datetime.date.today()
    return datetime.date.fromisoformat(raw)


def create_app() -> Flask:
    create_tables()
    app = Flask(__name__)

    @app.before_request
    def _open_db() -> None:
        db.connect(reuse_if_open=True)

    @app.teardown_request
    def _close_db(_error) -> None:
        if not db.is_closed():
            db.close()

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/events")
    def get_events():
        return jsonify([_serialize_event(event) for event in events.all_events()])

    @app.get("/events/current")
    def get_current_events():
        try:
            requested_date = _parse_date(request.args.get("date"))
        except ValueError:
            return jsonify({"error": "Invalid date format. Use YYYY-MM-DD"}), 400

        current = events.current_events(requested_date)
        return jsonify([_serialize_event(event) for event in current])

    return app


app = create_app()


if __name__ == "__main__":
    host = os.getenv("OLYMPBOT_API_HOST", "127.0.0.1")
    port = int(os.getenv("OLYMPBOT_API_PORT", "8080"))
    debug = os.getenv("OLYMPBOT_API_DEBUG", "").lower() in {"1", "true", "yes"}
    app.run(host=host, port=port, debug=debug)
