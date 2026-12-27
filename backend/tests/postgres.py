"""The test Postgres server: one database per pytest worker, emptied after each test.

The server is ``scripts/pg.sh test`` (127.0.0.1:5434, in tmpfs with durability
off), started on demand unless ``TEST_POSTGRES_URL`` points elsewhere (CI runs
it as a service container). It is the image production runs (pgvector), so the
tests see exactly the database the app gets.
"""

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import URL, Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError

from personal.infra.models import Base
from personal.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_URL = "postgresql+psycopg://postgres:postgres@127.0.0.1:5434/postgres"
#: A test that leaves a transaction open would make TRUNCATE wait forever.
TRUNCATE_LOCK_TIMEOUT = "10s"


def server_url() -> URL:
    return make_url(os.environ.get("TEST_POSTGRES_URL", DEFAULT_URL))


def _reachable() -> bool:
    engine = create_engine(server_url(), connect_args={"connect_timeout": 2})
    try:
        with engine.connect():
            return True
    except OperationalError:
        return False
    finally:
        engine.dispose()


def ensure_server() -> None:
    """Start the local test server if it is not up (never one given by URL)."""
    if _reachable():
        return
    if "TEST_POSTGRES_URL" in os.environ:
        raise RuntimeError(f"TEST_POSTGRES_URL is not reachable: {server_url()!r}")
    subprocess.run([str(ROOT / "scripts" / "pg.sh"), "test"], check=True)


@contextmanager
def _server() -> Iterator[Engine]:
    engine = create_engine(server_url(), isolation_level="AUTOCOMMIT")
    try:
        yield engine
    finally:
        engine.dispose()


def create_database(name: str, *, with_schema: bool) -> URL:
    """A new, empty database ``name`` (dropped first if a previous run left it).

    ``with_schema`` creates the models' tables (``create_all``, faster than the
    migrations; ``test_migrations`` checks that the two agree).
    """
    with _server() as server, server.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = server_url().set(database=name)
    if with_schema:
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(engine)
        engine.dispose()
    return url


def drop_database(name: str) -> None:
    with _server() as server, server.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def empty_tables(engine: Engine) -> None:
    """Delete every row, so the next test starts from the empty schema."""
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"SET LOCAL lock_timeout = '{TRUNCATE_LOCK_TIMEOUT}'"))
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def environment_for(settings: Settings) -> dict[str, str]:
    """The ``POSTGRES_*`` variables that make a process's ``Settings()`` use ``settings``' database."""
    return {
        "POSTGRES_HOST": settings.postgres_host,
        "POSTGRES_PORT": str(settings.postgres_port),
        "POSTGRES_DB": settings.postgres_db,
        "POSTGRES_USER": settings.postgres_user,
        "POSTGRES_PASSWORD": settings.postgres_password,
    }


def settings_for(url: URL, **fields: Any) -> Settings:
    """Settings that point the app at the database ``url``."""
    assert url.host and url.database and url.username and url.password is not None
    return Settings(
        postgres_host=url.host,
        postgres_port=url.port or 5432,
        postgres_db=url.database,
        postgres_user=url.username,
        postgres_password=url.password,
        **fields,
    )
