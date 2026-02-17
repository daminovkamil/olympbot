from typing import Optional

from .models import LastPostModel


def get() -> Optional[int]:
    row = LastPostModel.select().first()
    if row is None:
        return None
    return row.post_id


def update(post_id: int) -> None:
    put(post_id)


def put(post_id: int) -> None:
    LastPostModel.delete().execute()
    LastPostModel.create(post_id=post_id)
