from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from personal.infra.models import DomainEvent as DomainEventModel
from personal.infra.models import User


class EventLogRepository:
    """The append-only log of Domain events: the transactional outbox.

    Use cases :meth:`append` to it in their own unit of work, so an event is
    committed exactly when the change it describes is. The delivery worker
    reads an event back by id (:meth:`find`) once that unit of work commits.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def append(
        self,
        *,
        user: User,
        type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        payload: dict[str, Any],
        occurred_at: datetime,
    ) -> DomainEventModel:
        event = DomainEventModel(
            user_id=user.id,
            type=type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload,
            occurred_at=occurred_at,
        )
        self.session.add(event)
        self.session.flush()
        return event

    def find(self, event_id: UUID) -> DomainEventModel | None:
        """An event by id, whoever it belongs to: the delivery worker acts for the system."""
        return self.session.get(DomainEventModel, event_id)

    def list_for_user(self, *, user: User) -> list[DomainEventModel]:
        """The user's events, oldest first."""
        query = (
            select(DomainEventModel)
            .where(DomainEventModel.user_id == user.id)
            .order_by(DomainEventModel.occurred_at, DomainEventModel.id)
        )
        return list(self.session.scalars(query))
