from collections.abc import Sequence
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
    committed exactly when the change it describes is. The relay reads it the
    other way round: it claims the events nobody has handed on yet, hands them
    to Temporal and marks them dispatched, all in one transaction of its own.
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

    def claim_undispatched(self, *, limit: int) -> list[DomainEventModel]:
        """The oldest events not yet handed on, across all users, at most ``limit``.

        On Postgres the rows stay locked until the transaction ends and rows
        another relay holds are skipped (``FOR UPDATE SKIP LOCKED``), so two
        relays never claim the same event. SQLite has no row locks: its
        ``BEGIN IMMEDIATE`` write lock already lets only one relay in at a time.
        The ``dispatched_at IS NULL`` condition matches the partial index
        ``ix_domain_events_undispatched``, which is why the planner can use it.
        """
        query = (
            select(DomainEventModel)
            .where(DomainEventModel.dispatched_at.is_(None))
            .order_by(DomainEventModel.occurred_at, DomainEventModel.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(self.session.scalars(query))

    def mark_dispatched(self, events: Sequence[DomainEventModel], *, at: datetime) -> None:
        """Record that ``events`` were handed on; the only update an event ever gets.

        An event already marked keeps its first ``dispatched_at``.
        """
        for event in events:
            if event.dispatched_at is None:
                event.dispatched_at = at
        self.session.flush()
