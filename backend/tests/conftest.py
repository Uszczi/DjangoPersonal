"""Shared fixtures for the test suite.

Every test runs on Postgres (``tests/postgres.py``): each pytest worker has a
database with the full schema, emptied after every test. ``session`` serves
repository-level tests, and an app (``transport``) on the same database the
API tests. Users come from :func:`make_user`, other rows from the
factories in ``personal.infra.factories`` (bound to the test's session).
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from personal import wiring
from personal.core.accounts.ports import PasswordHasher, TokenService
from personal.entrypoints.http.app import create_app
from personal.infra import factories
from personal.infra.db import Database
from personal.infra.models import User
from personal.settings import Settings

from . import postgres
from .harness import ApiClient, FastAPITransport, Response, Transport

DEFAULT_PASSWORD = "StrongPass123!"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--snapshot-update",
        action="store_true",
        default=False,
        help="Rewrite the API contract snapshot instead of comparing against it.",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    # Once, in the controller; xdist workers find the server running.
    if not hasattr(session.config, "workerinput"):
        postgres.ensure_server()


@pytest.fixture(scope="session")
def database_url(worker_id: str) -> Iterator[URL]:
    """This worker's database, with the models' schema."""
    name = f"test_{worker_id}"
    url = postgres.create_database(name, with_schema=True)
    yield url
    postgres.drop_database(name)


@pytest.fixture
def empty_database_url(worker_id: str) -> Iterator[URL]:
    """A database of this worker's with no tables at all (no migrations run)."""
    name = f"empty_{worker_id}"
    yield postgres.create_database(name, with_schema=False)
    postgres.drop_database(name)


@pytest.fixture
def settings(database_url: URL) -> Settings:
    return postgres.settings_for(database_url, allowed_hosts=["testserver"])


@pytest.fixture
def database(settings: Settings, database_url: URL) -> Iterator[Database]:
    """The test database; every row the test wrote is gone afterwards."""
    database = Database(settings)
    yield database
    database.dispose()
    engine = create_engine(database_url)
    try:
        postgres.empty_tables(engine)
    finally:
        engine.dispose()


@pytest.fixture
def session(database: Database) -> Iterator[Session]:
    """A session on the test database; the factories write through it."""
    with database.session_factory() as session:
        factories.bind_session(session)
        yield session
        factories.bind_session(None)


@pytest.fixture
def app(settings: Settings, database: Database) -> Iterator[FastAPI]:
    app = create_app(settings)
    yield app
    app.state.database.dispose()


@pytest.fixture
def transport(app: FastAPI, session: Session) -> Transport:
    # The app reads through its own connection, so test rows must be committed.
    factories.bind_session(session, commit=True)
    return FastAPITransport(app)


@pytest.fixture
def password_hasher() -> PasswordHasher:
    return wiring.password_hasher()


@pytest.fixture
def span_exporter() -> InMemorySpanExporter:
    """Collects the spans :func:`tracer_provider` records (nothing leaves the process)."""
    return InMemorySpanExporter()


@pytest.fixture
def tracer_provider(span_exporter: InMemorySpanExporter) -> Iterator[TracerProvider]:
    """A provider for apps under test that exports synchronously to memory."""
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(span_exporter))
    yield provider
    provider.shutdown()


@pytest.fixture
def token_service(settings: Settings) -> TokenService:
    """Signs tokens exactly like the app under test (same settings)."""
    return wiring.token_service(settings)


@pytest.fixture
def make_user(session: Session, password_hasher: PasswordHasher) -> Callable[..., User]:
    """Create (and commit) a user; the password is hashed the way registration hashes it."""

    def make(
        username: str | None = None,
        *,
        password: str = DEFAULT_PASSWORD,
        password_hash: str | None = None,
        **fields: Any,
    ) -> User:
        if username is not None:
            fields["username"] = username
        encoded = password_hash if password_hash is not None else password_hasher.hash(password)
        user: User = factories.UserFactory.create(password=encoded, **fields)
        session.commit()
        return user

    return make


@pytest.fixture
def token_for(token_service: TokenService) -> Callable[[User], str]:
    return lambda user: token_service.issue(user).access


@pytest.fixture
def anon_client(transport: Transport) -> ApiClient:
    return ApiClient(transport)


@pytest.fixture
def client_for(
    anon_client: ApiClient, token_for: Callable[[User], str]
) -> Callable[[User], ApiClient]:
    return lambda user: anon_client.authenticated(token_for(user))


@pytest.fixture
def api_user(make_user: Callable[..., User]) -> User:
    return make_user("__default_test_user__")


@pytest.fixture
def api_client(client_for: Callable[[User], ApiClient], api_user: User) -> ApiClient:
    return client_for(api_user)


@pytest.fixture
def post_json(api_client: ApiClient) -> Callable[[str, Any], Response]:
    return api_client.post


@pytest.fixture
def patch_json(api_client: ApiClient) -> Callable[[str, Any], Response]:
    return api_client.patch


@pytest.fixture
def put_json(api_client: ApiClient) -> Callable[[str, Any], Response]:
    return api_client.put


@pytest.fixture
def auth_headers(
    make_user: Callable[..., User], token_for: Callable[[User], str]
) -> Callable[..., dict[str, str]]:
    def make(
        user: User | None = None,
        *,
        username: str = "testuser",
        password: str = DEFAULT_PASSWORD,
    ) -> dict[str, str]:
        if user is None:
            user = make_user(username, password=password)
        return {"Authorization": f"Bearer {token_for(user)}"}

    return make
