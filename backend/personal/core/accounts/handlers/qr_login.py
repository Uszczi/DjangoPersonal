"""Signing a browser in by scanning its QR code with the signed-in mobile app.

The browser starts a QR login and shows its code as a QR code; the app scans
it, shows the user which browser asks (:class:`DescribeQrLogin`) and, once the
user confirms, approves it (:class:`ApproveQrLogin`). Meanwhile the browser
polls with its own secret (:class:`PollQrLogin`) and receives a token pair for
the approving user, once.
"""

import secrets
from datetime import timedelta

from personal.core.accounts.contracts.qr_login import (
    QrLoginCode,
    QrLoginDetails,
    QrLoginPoll,
    QrLoginStarted,
    QrLoginStatus,
)
from personal.core.accounts.ports import RateLimiter, TokenService
from personal.core.shared.errors import NotFound, RateLimited
from personal.core.work import clock
from personal.infra.models import QrLogin, User
from personal.infra.repo import QrLoginRepository, UserRepository

#: How long a QR code can be scanned and approved; the browser shows a new one after.
QR_LOGIN_LIFETIME = timedelta(minutes=2)

_EXPIRED = "This QR code has expired. Show a new one in the browser."


class StartQrLogin:
    """Open a QR login for a browser that is not signed in.

    Anyone may call it, so each client address may open only
    :attr:`MAX_STARTS` per :attr:`WINDOW`; expired logins are swept on the way.
    """

    MAX_STARTS = 30
    WINDOW = timedelta(minutes=15)

    def __init__(
        self,
        qr_logins: QrLoginRepository,
        limiter: RateLimiter,
        *,
        client: str,
        user_agent: str,
    ):
        self.qr_logins = qr_logins
        self.limiter = limiter
        self.client = client
        self.user_agent = user_agent

    def execute(self) -> QrLoginStarted:
        window = self.limiter.hit(f"qr-login:{self.client}", window=self.WINDOW)
        if window.hits > self.MAX_STARTS:
            raise RateLimited(
                "Too many QR codes requested. Try again later.",
                retry_after=max(1, window.seconds_left),
            )
        now = clock.now()
        self.qr_logins.delete_expired(now)
        code = secrets.token_urlsafe(32)
        poll_secret = secrets.token_urlsafe(32)
        login = self.qr_logins.create(
            code=code,
            poll_secret=poll_secret,
            client_address=self.client,
            user_agent=self.user_agent,
            created_at=now,
            expires_at=now + QR_LOGIN_LIFETIME,
        )
        return QrLoginStarted(code=code, poll_secret=poll_secret, expires_at=login.expires_at)


def _open_login(qr_logins: QrLoginRepository, code: str) -> QrLogin:
    """The login a scanned code belongs to, while it can still be approved."""
    login = qr_logins.find_by_code(code)
    if login is None or login.expires_at <= clock.now() or login.user_id is not None:
        raise NotFound(_EXPIRED)
    return login


class DescribeQrLogin:
    """Which browser a scanned code belongs to, for the user to check before approving."""

    def __init__(self, qr_logins: QrLoginRepository):
        self.qr_logins = qr_logins

    def execute(self, data: QrLoginCode) -> QrLoginDetails:
        return QrLoginDetails.model_validate(_open_login(self.qr_logins, data.code))


class ApproveQrLogin:
    """Sign the browser that shows this code in as ``user``. A code is approved once."""

    def __init__(self, qr_logins: QrLoginRepository):
        self.qr_logins = qr_logins

    def execute(self, user: User, data: QrLoginCode) -> None:
        self.qr_logins.approve(_open_login(self.qr_logins, data.code), user=user)


class PollQrLogin:
    """The browser asks whether its login was approved; if so, it gets its tokens.

    The tokens are handed out once: the login is deleted with that answer.
    """

    def __init__(self, qr_logins: QrLoginRepository, users: UserRepository, tokens: TokenService):
        self.qr_logins = qr_logins
        self.users = users
        self.tokens = tokens

    def execute(self, data: QrLoginPoll) -> QrLoginStatus:
        login = self.qr_logins.find_by_poll_secret(data.poll_secret)
        if login is None or login.expires_at <= clock.now():
            return QrLoginStatus(status="expired")
        if login.user_id is None:
            return QrLoginStatus(status="pending")

        user = self.users.find(login.user_id)
        self.qr_logins.delete(login)
        if user is None or not user.is_active:
            return QrLoginStatus(status="expired")
        pair = self.tokens.issue(user)
        return QrLoginStatus(status="approved", access=pair.access, refresh=pair.refresh)
