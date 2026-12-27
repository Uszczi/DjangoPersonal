"""The relay: from the event log to exactly one workflow per event."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from sqlalchemy.orm import Session
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from personal.core.work import clock
from personal.entrypoints.relay.relay import dispatch_once, start_delivery, workflow_id
from personal.infra.db import Database
from personal.infra.models import User
from personal.infra.repo import EventLogRepository
from personal.settings import Settings
from personal.wiring import TemporalNotConfigured, temporal_client
from tests.entrypoints.temporal.helpers import TASK_QUEUE, record_event, temporal

NOW = datetime(2026, 12, 27, 12, 5, tzinfo=UTC)


@pytest.fixture
def user(make_user: Callable[..., User]) -> User:
    return make_user("relay-user")


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


def test_a_dispatched_event_runs_its_workflow_once(
    session: Session, database: Database, user: User
) -> None:
    event_id = record_event(session, user)

    async def scenario() -> tuple[int, int, str]:
        async with temporal(database) as env:
            first = await dispatch_once(env.client, database, task_queue=TASK_QUEUE)
            second = await dispatch_once(env.client, database, task_queue=TASK_QUEUE)
            envelope = await env.client.get_workflow_handle(workflow_id(event_id)).result()
            return first, second, envelope["id"]

    assert asyncio.run(scenario()) == (1, 0, str(event_id))
    [event] = EventLogRepository(session).list_for_user(user=user)
    assert event.dispatched_at == NOW


def test_a_crash_between_start_and_mark_starts_no_second_workflow(
    session: Session, database: Database, user: User
) -> None:
    event_id = record_event(session, user)

    async def scenario() -> tuple[bool, int, bool]:
        async with temporal(database) as env:
            # The relay started the workflow, then died before its commit.
            await start_delivery(env.client, event_id, task_queue=TASK_QUEUE)
            handle = env.client.get_workflow_handle(workflow_id(event_id))
            first_run = (await handle.describe()).run_id
            await handle.result()

            restarted = await start_delivery(env.client, event_id, task_queue=TASK_QUEUE)
            handed_on = await dispatch_once(env.client, database, task_queue=TASK_QUEUE)
            same_run = (await handle.describe()).run_id == first_run
            return restarted, handed_on, same_run

    assert asyncio.run(scenario()) == (False, 1, True)
    [event] = EventLogRepository(session).list_for_user(user=user)
    assert event.dispatched_at == NOW


class UnreachableTemporal:
    """A client whose every start fails, as when the Temporal server is down."""

    async def start_workflow(self, *args: Any, **kwargs: Any) -> None:
        raise RPCError("tcp connect error", RPCStatusCode.UNAVAILABLE, b"")


def test_an_unreachable_temporal_marks_nothing(
    session: Session, database: Database, user: User
) -> None:
    record_event(session, user)
    client = cast(Client, UnreachableTemporal())

    with pytest.raises(RPCError):
        asyncio.run(dispatch_once(client, database, task_queue=TASK_QUEUE))

    [event] = EventLogRepository(session).list_for_user(user=user)
    assert event.dispatched_at is None


def test_without_temporal_address_the_relay_refuses_to_start(settings: Settings) -> None:
    assert settings.temporal_address is None

    with pytest.raises(TemporalNotConfigured):
        asyncio.run(temporal_client(settings))
