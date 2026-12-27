"""Recording an event and running the real worker on a Temporal test server."""

from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid7

from sqlalchemy.orm import Session
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from personal.entrypoints.temporal.activities import EventActivities
from personal.entrypoints.temporal.worker import build_worker
from personal.entrypoints.temporal.workflows import DeliverEvent
from personal.infra.db import Database
from personal.infra.models import User
from personal.infra.repo import EventLogRepository

TASK_QUEUE = "test-webhooks"
OCCURRED_AT = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def record_event(session: Session, user: User) -> UUID:
    """A committed ``task.status_changed``, as ``UpdateTask`` records it."""
    event = EventLogRepository(session).append(
        user=user,
        type="task.status_changed",
        aggregate_type="task",
        aggregate_id=uuid7(),
        payload={"to_status": "Zrobione", "completed": True},
        occurred_at=OCCURRED_AT,
    )
    session.commit()
    return event.id


@asynccontextmanager
async def temporal(
    database: Database,
    *,
    load: Callable[..., Any] | None = None,
    delivery: Sequence[Callable[..., Any]] | None = None,
) -> AsyncIterator[WorkflowEnvironment]:
    """A time-skipping test server with the worker running on ``TASK_QUEUE``.

    The real workflow and activities, except that ``load`` replaces
    ``load_event`` and ``delivery`` the delivery steps (``announce_event``).
    """
    real = EventActivities(database)
    async with await WorkflowEnvironment.start_time_skipping() as env:
        if load is None and delivery is None:
            worker = build_worker(env.client, database, task_queue=TASK_QUEUE)
        else:
            worker = Worker(
                env.client,
                task_queue=TASK_QUEUE,
                workflows=[DeliverEvent],
                activities=[
                    load or real.load_event,
                    *(delivery if delivery is not None else [real.announce_event]),
                ],
            )
        async with worker:
            yield env
