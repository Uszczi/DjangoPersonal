"""QrLoginRepository: only hashes of the secrets are stored."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from personal.infra.repo import QrLoginRepository

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def test_the_secrets_are_stored_hashed_and_found_by_value(session: Session) -> None:
    logins = QrLoginRepository(session)
    login = logins.create(
        code="the-code",
        poll_secret="the-secret",
        client_address="203.0.113.7",
        user_agent="Firefox",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=2),
    )

    assert "the-code" not in (login.code_hash, login.poll_secret_hash)
    assert logins.find_by_code("the-code") is login
    assert logins.find_by_poll_secret("the-secret") is login
    assert logins.find_by_code("the-secret") is None
