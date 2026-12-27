from datetime import datetime

from personal.infra.models import User
from personal.infra.repo import EventLogRepository

from .contracts import EventData


def record(events: EventLogRepository, event: EventData, *, user: User, at: datetime) -> None:
    """Append ``event`` to the user's event log in the caller's unit of work.

    The caller passes the same ``clock.now()`` it stamps the change with, so
    the event's ``occurred_at`` is the moment of the change.
    """
    events.append(
        user=user,
        type=event.type,
        aggregate_type=event.aggregate_type,
        aggregate_id=event.aggregate_id,
        payload=event.model_dump(mode="json"),
        occurred_at=at,
    )
