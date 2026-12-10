from uuid import UUID

from fastapi import APIRouter, Response, status

from personal.core.counters import handlers
from personal.core.counters.contracts import (
    CounterEntryBulkDeleteRequest,
    CounterEntryBulkRequest,
    CounterEntryRequest,
    CounterEntryResponse,
    CounterRequest,
    CounterResponse,
    PatchedCounterEntryRequest,
    PatchedCounterRequest,
)
from personal.entrypoints.http.deps import (
    CounterEntryRepositoryDep,
    CounterRepositoryDep,
    CurrentUser,
    TimeZoneDep,
)

router = APIRouter(tags=['personal'])


@router.get('/counters/', operation_id='counters_list')
def list_counters(
    user: CurrentUser, counters: CounterRepositoryDep, tz: TimeZoneDep
) -> list[CounterResponse]:
    return [
        CounterResponse.model_validate(counter)
        for counter in handlers.ListCounters(counters, user, tz).execute()
    ]


@router.post('/counters/', status_code=status.HTTP_201_CREATED, operation_id='counters_create')
def create_counter(
    payload: CounterRequest, user: CurrentUser, counters: CounterRepositoryDep, tz: TimeZoneDep
) -> CounterResponse:
    counter = handlers.CreateCounter(counters, user, tz).execute(payload)
    return CounterResponse.model_validate(counter)


@router.get('/counters/{id}/', operation_id='counters_retrieve')
def get_counter(
    id: UUID, user: CurrentUser, counters: CounterRepositoryDep, tz: TimeZoneDep
) -> CounterResponse:
    return CounterResponse.model_validate(handlers.GetCounter(counters, user, tz).execute(id))


@router.patch('/counters/{id}/', operation_id='counters_partial_update')
def update_counter(
    id: UUID,
    payload: PatchedCounterRequest,
    user: CurrentUser,
    counters: CounterRepositoryDep,
    tz: TimeZoneDep,
) -> CounterResponse:
    counter = handlers.UpdateCounter(counters, user, tz).execute(id, payload)
    return CounterResponse.model_validate(counter)


@router.delete(
    '/counters/{id}/',
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id='counters_destroy',
)
def delete_counter(id: UUID, user: CurrentUser, counters: CounterRepositoryDep) -> None:
    handlers.DeleteCounter(counters, user).execute(id)


@router.get('/counter-entries/', operation_id='counter_entries_list')
def list_counter_entries(
    counter: UUID,
    user: CurrentUser,
    entries: CounterEntryRepositoryDep,
    counters: CounterRepositoryDep,
) -> list[CounterEntryResponse]:
    found = handlers.ListCounterEntries(entries, counters, user).execute(counter)
    return [CounterEntryResponse.model_validate(entry) for entry in found]


@router.post(
    '/counter-entries/',
    status_code=status.HTTP_201_CREATED,
    operation_id='counter_entries_create',
)
def create_counter_entry(
    payload: CounterEntryRequest,
    user: CurrentUser,
    entries: CounterEntryRepositoryDep,
    counters: CounterRepositoryDep,
) -> CounterEntryResponse:
    entry = handlers.CreateCounterEntry(entries, counters, user).execute(payload)
    return CounterEntryResponse.model_validate(entry)


@router.post(
    '/counter-entries/bulk/',
    status_code=status.HTTP_201_CREATED,
    operation_id='counter_entries_bulk_create',
)
def create_counter_entries(
    payload: CounterEntryBulkRequest,
    user: CurrentUser,
    entries: CounterEntryRepositoryDep,
    counters: CounterRepositoryDep,
) -> list[CounterEntryResponse]:
    """Add many entries to one Counter in one request; all are saved or none."""
    created = handlers.CreateCounterEntries(entries, counters, user).execute(payload)
    return [CounterEntryResponse.model_validate(entry) for entry in created]


@router.post(
    '/counter-entries/bulk-delete/',
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id='counter_entries_bulk_destroy',
)
def delete_counter_entries(
    payload: CounterEntryBulkDeleteRequest, user: CurrentUser, entries: CounterEntryRepositoryDep
) -> None:
    """Delete many entries in one request; all are deleted or none."""
    handlers.DeleteCounterEntries(entries, user).execute(payload)


@router.get('/counter-entries/{id}/', operation_id='counter_entries_retrieve')
def get_counter_entry(
    id: UUID, user: CurrentUser, entries: CounterEntryRepositoryDep
) -> CounterEntryResponse:
    return CounterEntryResponse.model_validate(handlers.GetCounterEntry(entries, user).execute(id))


@router.patch('/counter-entries/{id}/', operation_id='counter_entries_partial_update')
def update_counter_entry(
    id: UUID,
    payload: PatchedCounterEntryRequest,
    user: CurrentUser,
    entries: CounterEntryRepositoryDep,
) -> CounterEntryResponse:
    entry = handlers.UpdateCounterEntry(entries, user).execute(id, payload)
    return CounterEntryResponse.model_validate(entry)


@router.delete(
    '/counter-entries/{id}/',
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id='counter_entries_destroy',
)
def delete_counter_entry(id: UUID, user: CurrentUser, entries: CounterEntryRepositoryDep) -> None:
    handlers.DeleteCounterEntry(entries, user).execute(id)
