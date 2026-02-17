import datetime
import pathlib

from peewee import (
    AutoField,
    CharField,
    DateField,
    DateTimeField,
    ForeignKeyField,
    IntegerField,
    Model,
    SqliteDatabase,
    TextField,
)

BASE = pathlib.Path(__file__).parent
db = SqliteDatabase(
    BASE / "bot.db",
    pragmas={"foreign_keys": 1},
    check_same_thread=False,
)


class BaseModel(Model):
    class Meta:
        database = db


class EventModel(BaseModel):
    id = AutoField()
    event_id = IntegerField()
    activity_id = IntegerField()
    name = TextField()
    first_date = DateField(null=True)
    second_date = DateField(null=True)

    class Meta:
        table_name = "events"

    def dates(self) -> list[datetime.date]:
        today = datetime.date.today()
        result: list[datetime.date] = []

        if self.first_date is None:
            if self.second_date is None:
                return result
            result.extend(
                [self.second_date - datetime.timedelta(days=delta) for delta in (7, 3, 1)]
            )
        else:
            result.extend(
                [self.first_date - datetime.timedelta(days=delta) for delta in (7, 3, 1)]
            )
            if self.second_date is not None:
                duration = self.second_date - self.first_date
                if duration >= datetime.timedelta(days=13):
                    result.append(self.second_date - datetime.timedelta(days=7))
                if duration >= datetime.timedelta(days=6):
                    result.append(self.second_date - datetime.timedelta(days=3))
                if duration >= datetime.timedelta(days=3):
                    result.append(self.second_date - datetime.timedelta(days=1))

        return [item for item in result if item > today]


class EventSchedulerModel(BaseModel):
    id = AutoField()
    date = DateField()
    event = ForeignKeyField(
        EventModel,
        backref="scheduled_dates",
        column_name="event_id",
        on_delete="CASCADE",
    )

    class Meta:
        table_name = "event_scheduler"


class LastPostModel(BaseModel):
    post_id = IntegerField(primary_key=True)

    class Meta:
        table_name = "last_post"


class PageCacheModel(BaseModel):
    url = CharField(max_length=256, primary_key=True)
    html = TextField()
    loaded = DateTimeField(default=datetime.datetime.now)

    class Meta:
        table_name = "pages"


def create_tables() -> None:
    db.connect(reuse_if_open=True)
    db.create_tables(
        [EventModel, EventSchedulerModel, LastPostModel, PageCacheModel],
        safe=True,
    )
