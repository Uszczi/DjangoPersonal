from uuid import UUID

from personal.core.events.contracts import EventEnvelope
from personal.core.shared.errors import NotFound
from personal.infra.repo import EventLogRepository


class GetEventEnvelope:
    """A recorded Domain event in the shape a receiver gets.

    Not scoped to a user: only the delivery worker calls it, for an event id the
    use case recorded and handed to its workflow. Never expose it through a user-facing transport.
    """

    def __init__(self, events: EventLogRepository):
        self.events = events

    def execute(self, event_id: UUID) -> EventEnvelope:
        event = self.events.find(event_id)
        if event is None:
            raise NotFound("Domain event not found.")
        return EventEnvelope(
            id=event.id, type=event.type, occurred_at=event.occurred_at, data=event.payload
        )
