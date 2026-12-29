import hashlib
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from personal.infra.models import QrLogin as QrLoginModel
from personal.infra.models import User


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class QrLoginRepository:
    """Pending QR logins, looked up by either of their secrets.

    The secrets themselves are never stored, only their hashes, so a database
    dump cannot be used to approve a login or collect its tokens.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        code: str,
        poll_secret: str,
        client_address: str,
        user_agent: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> QrLoginModel:
        login = QrLoginModel(
            code_hash=_digest(code),
            poll_secret_hash=_digest(poll_secret),
            client_address=client_address[:64],
            user_agent=user_agent[:500],
            created_at=created_at,
            expires_at=expires_at,
        )
        self.session.add(login)
        self.session.flush()
        return login

    def find_by_code(self, code: str) -> QrLoginModel | None:
        query = select(QrLoginModel).where(QrLoginModel.code_hash == _digest(code))
        return self.session.scalars(query).first()

    def find_by_poll_secret(self, poll_secret: str) -> QrLoginModel | None:
        query = select(QrLoginModel).where(QrLoginModel.poll_secret_hash == _digest(poll_secret))
        return self.session.scalars(query).first()

    def approve(self, login: QrLoginModel, *, user: User) -> None:
        login.user_id = user.id
        self.session.flush()

    def delete(self, login: QrLoginModel) -> None:
        self.session.delete(login)
        self.session.flush()

    def delete_expired(self, moment: datetime) -> None:
        self.session.execute(delete(QrLoginModel).where(QrLoginModel.expires_at <= moment))
