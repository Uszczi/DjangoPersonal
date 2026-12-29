"""QR login: a browser is signed in once, by the user who approved its code."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from personal import wiring
from personal.core.accounts.contracts import QrLoginCode, QrLoginPoll, QrLoginStarted
from personal.core.accounts.handlers import (
    ApproveQrLogin,
    DescribeQrLogin,
    PollQrLogin,
    StartQrLogin,
)
from personal.core.shared.errors import NotFound, RateLimited
from personal.core.work import clock
from personal.infra.models import User
from personal.infra.rate_limit import InMemoryRateLimiter
from personal.settings import Settings

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def now(monkeypatch: pytest.MonkeyPatch) -> Callable[[timedelta], None]:
    """Freeze the clock at ``NOW``; call the result to move it forward."""
    current = [NOW]
    monkeypatch.setattr(clock, "now", lambda: current[0])

    def advance(by: timedelta) -> None:
        current[0] += by

    return advance


def _start(session: Session, client: str = "203.0.113.7") -> QrLoginStarted:
    handler = StartQrLogin(
        wiring.qr_login_repository(session),
        InMemoryRateLimiter(),
        client=client,
        user_agent="Firefox",
    )
    return handler.execute()


def _poll(session: Session, started: QrLoginStarted) -> tuple[str, str | None]:
    tokens = wiring.token_service(Settings())
    status = PollQrLogin(
        wiring.qr_login_repository(session), wiring.user_repository(session), tokens
    ).execute(QrLoginPoll(poll_secret=started.poll_secret))
    user_id = str(tokens.user_id_for(status.access)) if status.access else None
    return status.status, user_id


def _approve(session: Session, user: User, code: str) -> None:
    ApproveQrLogin(wiring.qr_login_repository(session)).execute(user, QrLoginCode(code=code))


def test_the_browser_gets_tokens_for_the_approving_user_once(
    session: Session, make_user: Callable[..., User], now: Callable[[timedelta], None]
) -> None:
    user = make_user("member")
    started = _start(session)
    assert _poll(session, started) == ("pending", None)

    _approve(session, user, started.code)

    assert _poll(session, started) == ("approved", str(user.id))
    assert _poll(session, started) == ("expired", None)


def test_the_app_sees_which_browser_asks(
    session: Session, now: Callable[[timedelta], None]
) -> None:
    started = _start(session, client="198.51.100.2")

    details = DescribeQrLogin(wiring.qr_login_repository(session)).execute(
        QrLoginCode(code=started.code)
    )

    assert (details.client_address, details.user_agent) == ("198.51.100.2", "Firefox")
    assert details.expires_at == NOW + timedelta(minutes=2)


def test_the_poll_secret_cannot_approve_and_the_code_cannot_collect(
    session: Session, make_user: Callable[..., User], now: Callable[[timedelta], None]
) -> None:
    user = make_user("member")
    started = _start(session)

    with pytest.raises(NotFound):
        _approve(session, user, started.poll_secret)
    _approve(session, user, started.code)
    swapped = QrLoginStarted(
        code=started.poll_secret, poll_secret=started.code, expires_at=started.expires_at
    )
    assert _poll(session, swapped) == ("expired", None)


def test_a_code_is_approved_once(
    session: Session, make_user: Callable[..., User], now: Callable[[timedelta], None]
) -> None:
    started = _start(session)
    _approve(session, make_user("first"), started.code)

    with pytest.raises(NotFound):
        _approve(session, make_user("second"), started.code)


def test_an_expired_code_can_be_neither_approved_nor_collected(
    session: Session, make_user: Callable[..., User], now: Callable[[timedelta], None]
) -> None:
    user = make_user("member")
    started = _start(session)
    _approve(session, user, started.code)
    late = _start(session)

    now(timedelta(minutes=2))

    with pytest.raises(NotFound):
        _approve(session, user, late.code)
    assert _poll(session, started) == ("expired", None)


def test_starting_sweeps_expired_logins(session: Session, now: Callable[[timedelta], None]) -> None:
    old = _start(session)
    now(timedelta(minutes=3))
    _start(session)

    assert wiring.qr_login_repository(session).find_by_poll_secret(old.poll_secret) is None


def test_one_client_may_start_only_so_many(
    session: Session, now: Callable[[timedelta], None]
) -> None:
    limiter = InMemoryRateLimiter()

    def start(client: str) -> QrLoginStarted:
        return StartQrLogin(
            wiring.qr_login_repository(session), limiter, client=client, user_agent=""
        ).execute()

    for _ in range(StartQrLogin.MAX_STARTS):
        start("203.0.113.7")
    with pytest.raises(RateLimited):
        start("203.0.113.7")
    start("198.51.100.2")
