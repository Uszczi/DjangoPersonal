"""QR logins: browsers waiting to be signed in from the mobile app.

Revision ID: 0030
Revises: 0029
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "qr_logins",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("poll_secret_hash", sa.String(length=64), nullable=False),
        sa.Column("client_address", sa.String(length=64), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_qr_logins_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qr_logins")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_qr_logins_code_hash")),
        sa.UniqueConstraint("poll_secret_hash", name=op.f("uq_qr_logins_poll_secret_hash")),
    )
    op.create_index(op.f("ix_qr_logins_expires_at"), "qr_logins", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_qr_logins_expires_at"), table_name="qr_logins")
    op.drop_table("qr_logins")
