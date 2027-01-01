from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, new_id


class QrLogin(Base):
    """A browser waiting to be signed in by a QR code scanned in the mobile app.

    Two secrets belong to it, and only their SHA-256 hashes are stored: the
    code shown in the QR (whoever can see the screen knows it) and the poll
    secret only the browser that started it holds, which alone can collect the
    tokens. ``user_id`` is set when a signed-in user approves it; the row is
    deleted when the browser collects its tokens, or swept after it expires.
    """

    __tablename__ = "qr_logins"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=new_id)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    poll_secret_hash: Mapped[str] = mapped_column(String(64), unique=True)
    #: Who started it, shown on the phone before the user approves.
    client_address: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )

    def __repr__(self) -> str:
        return f"<QrLogin {self.id} approved={self.user_id is not None}>"
