"""DeliverEvent: the workflow, its activity and the retry policy."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ActivityError, ApplicationError

from personal.entrypoints.temporal.workflows import DeliverEvent
from personal.infra.db import Database
from personal.infra.models import User
from tests.helpers import UNKNOWN_ID

from .helpers import TASK_QUEUE, record_event, temporal


def test_the_workflow_returns_the_events_envelope(
    session: Session, database: Database, make_user: Callable[..., User]
) -> None:
    event_id = record_event(session, make_user("events"))

    async def scenario() -> dict[str, Any]:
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


def test_a_failing_step_is_retried_until_it_succeeds(database: Database) -> None:
    attempts: list[int] = []

    @activity.defn(name="announce_event")
    async def flaky(event_id: str) -> dict[str, Any]:
        attempts.append(activity.info().attempt)
        if len(attempts) < 3:
            raise RuntimeError("receiver down")
        return {"id": event_id}

    async def scenario() -> dict[str, Any]:
        async with temporal(database, activities=[flaky]) as env:
            return await env.client.execute_workflow(
                DeliverEvent.run, "e1", id="event-e1", task_queue=TASK_QUEUE
            )

    assert asyncio.run(scenario()) == {"id": "e1"}
    assert attempts == [1, 2, 3]


def test_a_step_failing_for_a_day_fails_the_workflow(database: Database) -> None:
    attempts: list[int] = []

    @activity.defn(name="announce_event")
    async def down(event_id: str) -> dict[str, Any]:
        attempts.append(activity.info().attempt)
        raise RuntimeError("receiver down")

    async def scenario() -> None:
        async with temporal(database, activities=[down]) as env:
            await env.client.execute_workflow(
                DeliverEvent.run, "e1", id="event-e1", task_queue=TASK_QUEUE
            )

    with pytest.raises(WorkflowFailureError):
        asyncio.run(scenario())
    # 1 s doubling to the 1 h cap: 12 retries reach the first hour-long pause,
    # then about one an hour until 24 hours after the first attempt.
    assert 30 <= len(attempts) <= 40


def test_an_unknown_event_fails_at_once_without_retrying(database: Database) -> None:
    async def scenario() -> None:
        async with temporal(database) as env:
            await env.client.execute_workflow(
                DeliverEvent.run, UNKNOWN_ID, id=f"event-{UNKNOWN_ID}", task_queue=TASK_QUEUE
            )

    with pytest.raises(WorkflowFailureError) as raised:
        asyncio.run(scenario())

    failure = raised.value.cause
    assert isinstance(failure, ActivityError)
    assert isinstance(failure.cause, ApplicationError) and failure.cause.non_retryable
