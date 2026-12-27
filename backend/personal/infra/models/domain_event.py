from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, new_id


class DomainEvent(Base):
    """Something that happened to a user's data, recorded for the outside world.

    Appended in the same transaction as the change it describes (transactional
    outbox), so a rolled-back change never has an event and a committed one
    always does. Never updated except ``dispatched_at``, set once the relay has
    handed the event on for delivery; deleted only with its user.

    ``aggregate_id`` has no foreign key on purpose: it may point at any kind of
    row (``aggregate_type`` says which), and an event outlives the row it
    describes. ``occurred_at`` has no default: the use case passes its
    ``clock.now()``, the same moment as the change.
    """

    __tablename__ = "domain_events"

    __table_args__ = (
        Index(
            "ix_domain_events_undispatched",
            "occurred_at",
            sqlite_where=text("dispatched_at IS NULL"),
            postgresql_where=text("dispatched_at IS NULL"),
        ),
        Index("ix_domain_events_aggregate", "aggregate_type", "aggregate_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column(String(length=100))
    aggregate_id: Mapped[UUID]
    aggregate_type: Mapped[str] = mapped_column(String(length=50))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))

    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime)
    dispatched_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
