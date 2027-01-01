from datetime import datetime
from typing import Literal

from pydantic import Field

from personal.core.shared.base import BaseModel


class QrLoginStarted(BaseModel):
    """What a browser gets when it asks to be signed in by QR code.

    ``code`` goes into the QR code; ``poll_secret`` stays in the browser and is
    the only way to collect the tokens once the login is approved.
    """

    code: str
    poll_secret: str
    expires_at: datetime


class QrLoginCode(BaseModel):
    """The code read from the QR code by the signed-in app."""

    code: str = Field(min_length=1, max_length=200)


class QrLoginDetails(BaseModel):
    """The browser asking to be signed in, shown before the user approves it."""

    client_address: str
    user_agent: str
    created_at: datetime
    expires_at: datetime


class QrLoginPoll(BaseModel):
    poll_secret: str = Field(min_length=1, max_length=200)


class QrLoginStatus(BaseModel):
    """Where a QR login stands; the tokens come once, with ``approved``.

    ``expired`` also covers a login that is unknown or whose tokens were
    already collected: either way the browser has to start again.
    """

    status: Literal["pending", "approved", "expired"]
    access: str | None = None
    refresh: str | None = None
