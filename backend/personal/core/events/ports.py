from typing import Protocol
from uuid import UUID

from personal.core.shared.errors import DomainError


class EventsUnavailable(DomainError):
    """The event could not be handed on for delivery; the change is refused with it.

    Raised inside the use case's unit of work, so the change rolls back and the
    caller may simply try again (ADR 0004).
    """

    code = "events_unavailable"

    def __init__(self, message: str = "Event delivery is unavailable; try again.") -> None:
        super().__init__(message, status=503)


class EventPublisher(Protocol):
    """Starts the delivery of a recorded Domain event (implemented in ``infra/temporal.py``)."""

    def publish(self, event_id: UUID) -> None:
        """Start delivering the event ``event_id``, once however often it is called.

        Called before the unit of work commits: the delivery waits for the
        event's row and gives up quietly if it never commits. Raises
        :class:`EventsUnavailable` when the delivery could not be started.
        """
        ...
