"""DeliverEvent: the workflow, its activities and the retry policy."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session
from temporalio import activity
from temporalio.client import WorkflowFailureError

from personal.entrypoints.temporal.workflows import DeliverEvent
from personal.infra.db import Database
from personal.infra.models import User
from tests.helpers import UNKNOWN_ID

from .helpers import TASK_QUEUE, record_event, temporal


@activity.defn(name="load_event")
async def committed_event(event_id: str) -> dict[str, Any]:
    return {"id": event_id, "type": "task.status_changed"}


def test_the_workflow_returns_the_events_envelope(
    session: Session, database: Database, make_user: Callable[..., User]
) -> None:
    event_id = record_event(session, make_user("events"))

    async def scenario() -> dict[str, Any] | None:
        async with temporal(database) as env:
            return await env.client.execute_workflow(
                DeliverEvent.run, str(event_id), id=f"event-{event_id}", task_queue=TASK_QUEUE
            )

    envelope = asyncio.run(scenario())

    assert envelope == {
        "id": str(event_id),
        "type": "task.status_changed",
        "occurred_at": "2026-12-27T12:00:00Z",
        "data": {"to_status": "Zrobione", "completed": True},
    }


def test_an_event_that_never_commits_ends_without_delivery(database: Database) -> None:
    announced: list[dict[str, Any]] = []

    @activity.defn(name="announce_event")
    async def announce(envelope: dict[str, Any]) -> dict[str, Any]:
        announced.append(envelope)
        return envelope

    async def scenario() -> dict[str, Any] | None:
        async with temporal(database, delivery=[announce]) as env:
            return await env.client.execute_workflow(
                DeliverEvent.run, UNKNOWN_ID, id=f"event-{UNKNOWN_ID}", task_queue=TASK_QUEUE
            )

    assert asyncio.run(scenario()) is None
    assert announced == []


def test_an_event_committed_after_the_start_is_delivered(database: Database) -> None:
    looks: list[str] = []

    @activity.defn(name="load_event")
    async def commits_late(event_id: str) -> dict[str, Any] | None:
        looks.append(event_id)
        # The use case's unit of work commits between the second and third look.
        return {"id": event_id, "type": "task.status_changed"} if len(looks) > 2 else None

    async def scenario() -> dict[str, Any] | None:
        async with temporal(database, load=commits_late) as env:
            return await env.client.execute_workflow(
                DeliverEvent.run, "e1", id="event-e1", task_queue=TASK_QUEUE
            )

    assert asyncio.run(scenario()) == {"id": "e1", "type": "task.status_changed"}
    assert len(looks) == 3


def test_a_failing_step_is_retried_until_it_succeeds(database: Database) -> None:
    attempts: list[int] = []

    @activity.defn(name="announce_event")
    async def flaky(envelope: dict[str, Any]) -> dict[str, Any]:
        attempts.append(activity.info().attempt)
        if len(attempts) < 3:
            raise RuntimeError("receiver down")
        return envelope

    async def scenario() -> dict[str, Any] | None:
        async with temporal(database, load=committed_event, delivery=[flaky]) as env:
            return await env.client.execute_workflow(
                DeliverEvent.run, "e1", id="event-e1", task_queue=TASK_QUEUE
            )

    assert asyncio.run(scenario()) == {"id": "e1", "type": "task.status_changed"}
    assert attempts == [1, 2, 3]


def test_a_step_failing_for_a_day_fails_the_workflow(database: Database) -> None:
    attempts: list[int] = []

    @activity.defn(name="announce_event")
    async def down(envelope: dict[str, Any]) -> dict[str, Any]:
        attempts.append(activity.info().attempt)
        raise RuntimeError("receiver down")

    async def scenario() -> None:
        async with temporal(database, load=committed_event, delivery=[down]) as env:
            await env.client.execute_workflow(
                DeliverEvent.run, "e1", id="event-e1", task_queue=TASK_QUEUE
            )

    with pytest.raises(WorkflowFailureError):
        asyncio.run(scenario())
    # 1 s doubling to the 1 h cap: 12 retries reach the first hour-long pause,
    # then about one an hour until 24 hours after the first attempt.
    assert 30 <= len(attempts) <= 40
