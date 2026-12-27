"""TemporalEventPublisher: one DeliverEvent per event, started from a use case's thread."""

import asyncio
from collections.abc import Callable
from typing import Any

import anyio.to_thread
import pytest
from sqlalchemy.orm import Session
from temporalio.client import Client

from personal import wiring
from personal.core.events.ports import EventsUnavailable
from personal.infra.db import Database
from personal.infra.models import User
from personal.infra.temporal import (
    TemporalEventPublisher,
    UndeliveredEventPublisher,
    workflow_id,
)
from personal.settings import Settings
from tests.entrypoints.temporal.helpers import TASK_QUEUE, record_event, temporal


def test_publishing_twice_delivers_the_event_once(
    session: Session, database: Database, make_user: Callable[..., User]
) -> None:
    event_id = record_event(session, make_user("publisher"))

    async def scenario() -> tuple[dict[str, Any], bool]:
        async with temporal(database) as env:

            async def connect() -> Client:
                return env.client

            publisher = TemporalEventPublisher(connect, task_queue=TASK_QUEUE)
            handle = env.client.get_workflow_handle(workflow_id(event_id))
            # The use cases run in worker threads, as in FastAPI and the MCP server.
            await anyio.to_thread.run_sync(publisher.publish, event_id)
            first_run = (await handle.describe()).run_id
            envelope = await handle.result()

            await anyio.to_thread.run_sync(publisher.publish, event_id)
            same_run = (await handle.describe()).run_id == first_run
            return envelope, same_run

    envelope, same_run = asyncio.run(scenario())

    assert envelope["id"] == str(event_id)
    assert same_run


def test_an_unreachable_temporal_refuses_the_change(
    session: Session, make_user: Callable[..., User]
) -> None:
    event_id = record_event(session, make_user("offline"))

    async def connect() -> Client:
        raise RuntimeError("Failed client connect: tcp connect error")

    async def scenario() -> None:
        publisher = TemporalEventPublisher(connect, task_queue=TASK_QUEUE)
        await anyio.to_thread.run_sync(publisher.publish, event_id)

    with pytest.raises(EventsUnavailable) as raised:
        asyncio.run(scenario())
    assert raised.value.status == 503


def test_without_temporal_address_events_are_only_recorded(settings: Settings) -> None:
    assert settings.temporal_address is None

    assert isinstance(wiring.event_publisher(settings), UndeliveredEventPublisher)
    with pytest.raises(wiring.TemporalNotConfigured):
        asyncio.run(wiring.temporal_client(settings))
