from datetime import datetime

from personal.infra.models import User
from personal.infra.repo import EventLogRepository

from .contracts import EventData
from .ports import EventPublisher


def record(
    events: EventLogRepository,
    publisher: EventPublisher,
    event: EventData,
    *,
    user: User,
    at: datetime,
) -> None:
    """Append ``event`` to the user's event log and start its delivery.

    Both happen in the caller's unit of work, before it commits (ADR 0004): if
    the delivery cannot be started, :class:`~.ports.EventsUnavailable` rolls
    the change back with it; if the change rolls back after the start, the
    delivery finds no event and ends without sending anything. The caller
    passes the same ``clock.now()`` it stamps the change with, so the event's
    ``occurred_at`` is the moment of the change.
    """
    row = events.append(
        user=user,
        type=event.type,
        aggregate_type=event.aggregate_type,
        aggregate_id=event.aggregate_id,
        payload=event.model_dump(mode="json"),
        occurred_at=at,
    )
    publisher.publish(row.id)
