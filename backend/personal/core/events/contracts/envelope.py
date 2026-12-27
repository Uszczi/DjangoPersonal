from datetime import datetime
from typing import Any
from uuid import UUID

from personal.core.shared.base import BaseModel


class EventEnvelope(BaseModel):
    """What a receiver gets for every event, whatever its type.

    ``id`` is the Domain event's id: the same on every retry of a Delivery, so
    a receiver deduplicates by it. ``data`` is the event type's payload.
    """

    id: UUID
    type: str
    occurred_at: datetime
    data: dict[str, Any]
