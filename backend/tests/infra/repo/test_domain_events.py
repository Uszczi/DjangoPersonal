"""EventLogRepository: appending events and reading them back."""

from datetime import UTC, datetime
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


def test_an_appended_event_is_listed_for_its_user(session: Session, user: User) -> None:
    event = _append(session, user)

    assert EventLogRepository(session).list_for_user(user=user) == [event]
    assert event.payload == {"to_status": "Zrobione"}


def test_find_returns_any_users_event(session: Session, user: User) -> None:
    other = UserRepository(session).create(username="other", password_hash="hash")
    event = _append(session, other)

    assert EventLogRepository(session).find(event.id) == event
    assert EventLogRepository(session).find(uuid7()) is None


def test_deleting_a_user_deletes_their_events(session: Session, user: User) -> None:
    other = UserRepository(session).create(username="other", password_hash="hash")
    _append(session, user)
    kept = _append(session, other)

    UserRepository(session).delete(user)
    session.commit()

    assert count_rows(session, DomainEvent) == 1
    assert EventLogRepository(session).list_for_user(user=other) == [kept]
