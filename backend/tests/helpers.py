"""Small helpers shared by the database-level tests."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

#: A well-formed id no row has (every id is a UUIDv7 made from the clock).
UNKNOWN_ID = str(UUID("00000000-0000-7000-8000-000000000000"))


def count_rows(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


class RecordingPublisher:
    """An ``EventPublisher`` that remembers the event ids it was asked to deliver.

    With ``fail`` set it raises ``fail`` instead, as Temporal being down does.
    """

    def __init__(self, fail: Exception | None = None) -> None:
        self.published: list[UUID] = []
        self.fail = fail

    def publish(self, event_id: UUID) -> None:
        if self.fail is not None:
            raise self.fail
        self.published.append(event_id)
