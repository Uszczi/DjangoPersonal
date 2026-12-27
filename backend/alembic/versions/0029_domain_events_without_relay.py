"""Domain events: drop the relay's bookkeeping (ADR 0004).

The use case starts each event's workflow itself, so nothing polls the log for
undispatched events any more.

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_domain_events_undispatched", table_name="domain_events")
    op.drop_column("domain_events", "dispatched_at")


def downgrade() -> None:
    op.add_column(
        "domain_events",
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_domain_events_undispatched",
        "domain_events",
        ["occurred_at"],
        unique=False,
        postgresql_where=sa.text("dispatched_at IS NULL"),
    )
