from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from personal.infra.models import Counter as CounterModel
from personal.infra.models import CounterEntry as CounterEntryModel
from personal.infra.models import User


class CounterRepository:
    """Every database access the ``counters`` use cases need for counters.

    Every counter it returns carries ``entry_count`` and ``total``, computed
    from its entries.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def _with_totals(self, *conditions: ColumnElement[bool]) -> list[CounterModel]:
        # Most recently used first: the newest entry added, or the counter's own
        # creation while it has none.
        last_activity = func.coalesce(
            func.max(CounterEntryModel.created_at), CounterModel.created_at
        )
        query = (
            select(
                CounterModel,
                func.count(CounterEntryModel.id),
                func.coalesce(func.sum(CounterEntryModel.value), 0),
            )
            .outerjoin(CounterEntryModel, CounterEntryModel.counter_id == CounterModel.id)
            .where(*conditions)
            .group_by(CounterModel.id)
            .order_by(last_activity.desc(), CounterModel.id.desc())
        )
        counters = []
        for counter, count, total in self.session.execute(query):
            counter.entry_count = count
            counter.total = int(total)
            counters.append(counter)
        return counters

    def list_all(self, *, user: User) -> list[CounterModel]:
        """Every counter for ``user``, latest entry added first, with count and total."""
        return self._with_totals(CounterModel.user_id == user.id)

    def find(self, counter_id: UUID, *, user: User) -> CounterModel | None:
        """The counter with this id for ``user`` (with count and total), or ``None``."""
        found = self._with_totals(CounterModel.id == counter_id, CounterModel.user_id == user.id)
        return found[0] if found else None

    def entry_times(
        self, counters: Sequence[CounterModel], *, user: User
    ) -> dict[UUID, list[datetime]]:
        """When each of ``user``'s entries in these counters happened, by counter id."""
        times: dict[UUID, list[datetime]] = {counter.id: [] for counter in counters}
        if not times:
            return times
        query = select(CounterEntryModel.counter_id, CounterEntryModel.occurred_at).where(
            CounterEntryModel.user_id == user.id, CounterEntryModel.counter_id.in_(times)
        )
        for counter_id, occurred_at in self.session.execute(query):
            times[counter_id].append(occurred_at)
        return times

    def save(self, counter: CounterModel) -> CounterModel:
        """Persist a new or existing counter and return it with fresh totals."""
        self.session.add(counter)
        self.session.flush()
        refreshed = self.find(counter.id, user=counter.user)
        assert refreshed is not None
        return refreshed

    def delete(self, counter: CounterModel) -> None:
        """Delete a counter; its entries cascade away in the database."""
        self.session.delete(counter)
        self.session.flush()


class CounterEntryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_counter(self, counter_id: UUID, *, user: User) -> list[CounterEntryModel]:
        """Every entry of ``user`` in this counter, newest first."""
        query = (
            select(CounterEntryModel)
            .where(CounterEntryModel.counter_id == counter_id, CounterEntryModel.user_id == user.id)
            .order_by(CounterEntryModel.occurred_at.desc(), CounterEntryModel.id.desc())
        )
        return list(self.session.scalars(query))

    def find(self, entry_id: UUID, *, user: User) -> CounterEntryModel | None:
        query = select(CounterEntryModel).where(
            CounterEntryModel.id == entry_id, CounterEntryModel.user_id == user.id
        )
        return self.session.scalars(query).first()

    def find_many(self, entry_ids: Sequence[UUID], *, user: User) -> list[CounterEntryModel]:
        """The entries of ``user`` among these ids; unknown and other users' ids are skipped."""
        query = select(CounterEntryModel).where(
            CounterEntryModel.id.in_(entry_ids), CounterEntryModel.user_id == user.id
        )
        return list(self.session.scalars(query))

    def save(self, entry: CounterEntryModel) -> CounterEntryModel:
        self.session.add(entry)
        self.session.flush()
        return entry

    def save_all(self, entries: Sequence[CounterEntryModel]) -> list[CounterEntryModel]:
        """Persist many entries with one flush."""
        self.session.add_all(entries)
        self.session.flush()
        return list(entries)

    def delete(self, entry: CounterEntryModel) -> None:
        self.session.delete(entry)
        self.session.flush()

    def delete_all(self, entries: Sequence[CounterEntryModel]) -> None:
        """Delete many entries with one flush."""
        for entry in entries:
            self.session.delete(entry)
        self.session.flush()
