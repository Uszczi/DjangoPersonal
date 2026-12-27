from typing import ClassVar
from uuid import UUID

from personal.core.shared.base import BaseModel


class EventData(BaseModel):
    """The payload of one kind of Domain event (the envelope's ``data``).

    Each subclass names its ``type`` (``<aggregate>.<past-tense verb>``, part of
    the published contract, so never renamed) and the kind of row it is about.
    """

    type: ClassVar[str]
    aggregate_type: ClassVar[str]

    @property
    def aggregate_id(self) -> UUID:
        """The id of the row the event is about."""
        raise NotImplementedError
