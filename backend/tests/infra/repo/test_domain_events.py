"""EventLogRepository: appending events, and the relay's claim and mark."""

from datetime import UTC, datetime, timedelta
from uuid import uuid7

from sqlalchemy.orm import Session

from personal.infra.models import DomainEvent, User
from personal.infra.repo import EventLogRepository, UserRepository
from tests.helpers import count_rows

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def _append(session: Session, user: User, at: datetime = NOW) -> DomainEvent:
    return EventLogRepository(session).append(
        user=user,
        type="task.status_changed",
        aggregate_type="task",
        aggregate_id=uuid7(),
        payload={"to_status": "Zrobione"},
        occurred_at=at,
    )


def test_an_appended_event_waits_for_the_relay(session: Session, user: User) -> None:
    event = _append(session, user)

    assert EventLogRepository(session).list_for_user(user=user) == [event]
    assert event.dispatched_at is None
    assert event.payload == {"to_status": "Zrobione"}


def test_claim_returns_the_oldest_undispatched_events_of_every_user(
    session: Session, user: User
) -> None:
    other = UserRepository(session).create(username="other", password_hash="hash")
    newest = _append(session, user, NOW)
    oldest = _append(session, other, NOW - timedelta(minutes=2))
    middle = _append(session, user, NOW - timedelta(minutes=1))
    events = EventLogRepository(session)

    assert events.claim_undispatched(limit=10) == [oldest, middle, newest]
    assert events.claim_undispatched(limit=2) == [oldest, middle]


def test_a_dispatched_event_is_not_claimed_again(session: Session, user: User) -> None:
    first = _append(session, user, NOW - timedelta(minutes=1))
    second = _append(session, user, NOW)
    events = EventLogRepository(session)

    events.mark_dispatched([first], at=NOW)

    assert first.dispatched_at == NOW
    assert events.claim_undispatched(limit=10) == [second]


def test_marking_again_keeps_the_first_dispatch_time(session: Session, user: User) -> None:
    event = _append(session, user)
    events = EventLogRepository(session)

    events.mark_dispatched([event], at=NOW)
    events.mark_dispatched([event], at=NOW + timedelta(hours=1))

    assert event.dispatched_at == NOW


def test_deleting_a_user_deletes_their_events(session: Session, user: User) -> None:
    other = UserRepository(session).create(username="other", password_hash="hash")
    _append(session, user)
    kept = _append(session, other)

    UserRepository(session).delete(user)
    session.commit()

    assert count_rows(session, DomainEvent) == 1
    assert EventLogRepository(session).list_for_user(user=other) == [kept]
