import datetime
from typing import Optional

from .models import EventModel, EventSchedulerModel

Event = EventModel


def get_event(**kwargs) -> Optional[Event]:
    query = Event.select()

    if kwargs.keys() == {"id"}:
        query = query.where(Event.id == kwargs["id"])
    elif kwargs.keys() == {"event_id", "activity_id"}:
        query = query.where(
            (Event.event_id == kwargs["event_id"])
            & (Event.activity_id == kwargs["activity_id"])
        )
    else:
        return None

    return query.first()


def all_events() -> list[Event]:
    return list(Event.select())


def save_event(event: Event) -> None:
    model = Event.create(
        event_id=event.event_id,
        activity_id=event.activity_id,
        name=event.name,
        first_date=event.first_date,
        second_date=event.second_date,
    )
    event.id = model.id

    schedule_dates = model.dates()
    if not schedule_dates:
        return

    EventSchedulerModel.insert_many(
        [{"date": schedule_date, "event": model.id} for schedule_date in schedule_dates]
    ).execute()


def delete_event(event_id: int) -> None:
    Event.delete().where(Event.id == event_id).execute()


def current_events(date: datetime.date) -> list[Event]:
    query = (
        Event.select()
        .join(EventSchedulerModel)
        .where(EventSchedulerModel.date <= date)
        .distinct()
    )
    return list(query)


def delete_current(date: datetime.date) -> None:
    EventSchedulerModel.delete().where(EventSchedulerModel.date <= date).execute()
