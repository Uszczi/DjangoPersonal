"""The SQLite unit of work under concurrent writers (local development)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from personal.core.counters import handlers
from personal.core.counters.contracts import CounterEntryRequest
from personal.infra.db import Database
from personal.infra.models import Counter, User
from personal.infra.repo import CounterEntryRepository, CounterRepository
from personal.wiring import user_repository


def test_concurrent_writes_wait_for_each_other(database: Database) -> None:
    """Each request writes in its own thread; none may fail with "database is locked"."""
    with database.transaction() as session:
        user = user_repository(session).create(username='u', password_hash='x')
        counter = Counter(user=user, name='Kawa')
        session.add(counter)
        session.flush()
        user_id, counter_id = user.id, counter.id

    def add_entry(_: int) -> None:
        # A read before the write, like every request (the user, the Counter).
        with database.transaction() as session:
            user = session.get(User, user_id)
            assert user is not None
            handlers.CreateCounterEntry(
                CounterEntryRepository(session), CounterRepository(session), user
            ).execute(CounterEntryRequest(counter=counter_id, occurred_at=datetime.now(UTC)))

    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(add_entry, range(40)))

    with database.transaction() as session:
        owner = session.get(User, user_id)
        assert owner is not None
        assert len(CounterEntryRepository(session).list_for_counter(counter_id, user=owner)) == 40
