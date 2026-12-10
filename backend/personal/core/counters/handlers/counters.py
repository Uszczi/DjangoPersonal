from datetime import UTC, tzinfo
from uuid import UUID

from personal.core.counters.recency import recency
from personal.core.shared.errors import NotFound
from personal.core.work import clock
from personal.core.shared.patch import apply_provided
from personal.infra.models import Counter as CounterModel
from personal.infra.models import CounterEntry as CounterEntryModel
from personal.infra.models import User
from personal.infra.repo import CounterEntryRepository, CounterRepository

from ..contracts import (
    CounterEntryBulkDeleteRequest,
    CounterEntryBulkRequest,
    CounterEntryRequest,
    CounterRequest,
    PatchedCounterEntryRequest,
    PatchedCounterRequest,
)


def _get_counter(repository: CounterRepository, counter_id: UUID, *, user: User) -> CounterModel:
    counter = repository.find(counter_id, user=user)
    if counter is None:
        raise NotFound('Counter not found.')
    return counter


def _with_recency(
    repository: CounterRepository, counters: list[CounterModel], *, user: User, tz: tzinfo
) -> list[CounterModel]:
    """Fill in each counter's streak and days since its last entry, as of now in ``tz``."""
    now = clock.now()
    times = repository.entry_times(counters, user=user)
    for counter in counters:
        found = recency(times[counter.id], now=now, tz=tz)
        counter.streak_days = found.streak_days
        counter.days_since_last_entry = found.days_since_last_entry
    return counters


def _get_entry(
    repository: CounterEntryRepository, entry_id: UUID, *, user: User
) -> CounterEntryModel:
    entry = repository.find(entry_id, user=user)
    if entry is None:
        raise NotFound('Counter entry not found.')
    return entry


class ListCounters:
    """``tz`` is the caller's time zone: it sets where days begin for the streak."""

    def __init__(self, counters: CounterRepository, user: User, tz: tzinfo = UTC):
        self.counters = counters
        self.user = user
        self.tz = tz

    def execute(self) -> list[CounterModel]:
        counters = self.counters.list_all(user=self.user)
        return _with_recency(self.counters, counters, user=self.user, tz=self.tz)


class GetCounter:
    """``tz`` is the caller's time zone: it sets where days begin for the streak."""

    def __init__(self, counters: CounterRepository, user: User, tz: tzinfo = UTC):
        self.counters = counters
        self.user = user
        self.tz = tz

    def execute(self, counter_id: UUID) -> CounterModel:
        counter = _get_counter(self.counters, counter_id, user=self.user)
        return _with_recency(self.counters, [counter], user=self.user, tz=self.tz)[0]


class CreateCounter:
    """``tz`` is the caller's time zone: it sets where days begin for the streak."""

    def __init__(self, counters: CounterRepository, user: User, tz: tzinfo = UTC):
        self.counters = counters
        self.user = user
        self.tz = tz

    def execute(self, data: CounterRequest) -> CounterModel:
        counter = self.counters.save(CounterModel(user=self.user, name=data.name, color=data.color))
        return _with_recency(self.counters, [counter], user=self.user, tz=self.tz)[0]


class UpdateCounter:
    """``tz`` is the caller's time zone: it sets where days begin for the streak."""

    def __init__(self, counters: CounterRepository, user: User, tz: tzinfo = UTC):
        self.counters = counters
        self.user = user
        self.tz = tz

    def execute(self, counter_id: UUID, data: PatchedCounterRequest) -> CounterModel:
        counter = _get_counter(self.counters, counter_id, user=self.user)
        apply_provided(data, counter)
        counter = self.counters.save(counter)
        return _with_recency(self.counters, [counter], user=self.user, tz=self.tz)[0]


class DeleteCounter:
    def __init__(self, counters: CounterRepository, user: User):
        self.counters = counters
        self.user = user

    def execute(self, counter_id: UUID) -> None:
        self.counters.delete(_get_counter(self.counters, counter_id, user=self.user))


class ListCounterEntries:
    """List one counter's entries, newest first."""

    def __init__(
        self, entries: CounterEntryRepository, counters: CounterRepository, user: User
    ):
        self.entries = entries
        self.counters = counters
        self.user = user

    def execute(self, counter_id: UUID) -> list[CounterEntryModel]:
        _get_counter(self.counters, counter_id, user=self.user)
        return self.entries.list_for_counter(counter_id, user=self.user)


class GetCounterEntry:
    def __init__(self, entries: CounterEntryRepository, user: User):
        self.entries = entries
        self.user = user

    def execute(self, entry_id: UUID) -> CounterEntryModel:
        return _get_entry(self.entries, entry_id, user=self.user)


class CreateCounterEntry:
    def __init__(
        self, entries: CounterEntryRepository, counters: CounterRepository, user: User
    ):
        self.entries = entries
        self.counters = counters
        self.user = user

    def execute(self, data: CounterEntryRequest) -> CounterEntryModel:
        entry = CounterEntryModel(
            user=self.user,
            counter=_get_counter(self.counters, data.counter, user=self.user),
            value=data.value,
            occurred_at=data.occurred_at,
            note=data.note,
        )
        return self.entries.save(entry)


class CreateCounterEntries:
    """Add many entries to one Counter at once (days picked in a calendar).

    All or nothing: the entries are written in the caller's unit of work, so
    a failure leaves none of them. They come back in the order given.
    """

    def __init__(
        self, entries: CounterEntryRepository, counters: CounterRepository, user: User
    ):
        self.entries = entries
        self.counters = counters
        self.user = user

    def execute(self, data: CounterEntryBulkRequest) -> list[CounterEntryModel]:
        counter = _get_counter(self.counters, data.counter, user=self.user)
        return self.entries.save_all(
            [
                CounterEntryModel(
                    user=self.user,
                    counter=counter,
                    value=item.value,
                    occurred_at=item.occurred_at,
                    note=item.note,
                )
                for item in data.entries
            ]
        )


class UpdateCounterEntry:
    """Apply the supplied fields to an existing entry (PATCH); it stays in its counter."""

    def __init__(self, entries: CounterEntryRepository, user: User):
        self.entries = entries
        self.user = user

    def execute(self, entry_id: UUID, data: PatchedCounterEntryRequest) -> CounterEntryModel:
        entry = _get_entry(self.entries, entry_id, user=self.user)
        apply_provided(data, entry)
        return self.entries.save(entry)


class DeleteCounterEntry:
    def __init__(self, entries: CounterEntryRepository, user: User):
        self.entries = entries
        self.user = user

    def execute(self, entry_id: UUID) -> None:
        self.entries.delete(_get_entry(self.entries, entry_id, user=self.user))


class DeleteCounterEntries:
    """Delete many entries at once (days cleared in a calendar).

    All or nothing: if any id is not one of the user's entries, nothing is
    deleted and the whole request is a ``NotFound``.
    """

    def __init__(self, entries: CounterEntryRepository, user: User):
        self.entries = entries
        self.user = user

    def execute(self, data: CounterEntryBulkDeleteRequest) -> None:
        wanted = set(data.ids)
        found = self.entries.find_many(list(wanted), user=self.user)
        if len(found) != len(wanted):
            raise NotFound('Counter entry not found.')
        self.entries.delete_all(found)
