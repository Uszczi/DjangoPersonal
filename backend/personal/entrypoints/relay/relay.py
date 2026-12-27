"""The outbox relay: from the event log to one workflow per event.

Each pass claims a batch of undispatched events, starts ``DeliverEvent`` for
each under the workflow id ``event-<event id>``, and marks the batch
dispatched, all in one transaction. The rows stay claimed while the workflows
start (on Postgres, ``FOR UPDATE SKIP LOCKED`` keeps a second relay off them).

Crash-safe at every point. Before the commit nothing is marked, so the next
pass claims the events again; a workflow that already started is then refused
by Temporal (the id is taken and the reuse policy rejects duplicates) and the
relay just marks the event. Delivery is therefore at-least-once with exactly
one workflow per event.
"""

import asyncio
import logging
from uuid import UUID

from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from personal import wiring
from personal.core.work import clock
from personal.entrypoints.temporal.workflows import DeliverEvent
from personal.infra.db import Database
from personal.settings import Settings

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
POLL_INTERVAL_SECONDS = 1.0


def workflow_id(event_id: UUID) -> str:
    """The event's workflow id: Temporal's deduplication key for it."""
    return f"event-{event_id}"


async def start_delivery(client: Client, event_id: UUID, *, task_queue: str) -> bool:
    """Start the event's workflow; ``False`` if it had already been started."""
    try:
        await client.start_workflow(
            DeliverEvent.run,
            str(event_id),
            id=workflow_id(event_id),
            task_queue=task_queue,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
    except WorkflowAlreadyStartedError:
        return False
    return True


async def dispatch_once(
    client: Client, database: Database, *, task_queue: str, limit: int = BATCH_SIZE
) -> int:
    """One pass of the relay; returns how many events it handed on.

    The session is synchronous and stays open across the ``await``s: the relay
    process does nothing else, so blocking its loop on the database is fine,
    and the transaction has to span the starts to keep the rows claimed.
    """
    with database.transaction() as session:
        events = wiring.event_log_repository(session)
        claimed = events.claim_undispatched(limit=limit)
        for event in claimed:
            started = await start_delivery(client, event.id, task_queue=task_queue)
            logger.info("event_dispatched id=%s type=%s started=%s", event.id, event.type, started)
        events.mark_dispatched(claimed, at=clock.now())
        return len(claimed)


async def run(settings: Settings, *, poll_interval: float = POLL_INTERVAL_SECONDS) -> None:
    """Relay forever; a full batch is followed at once by the next."""
    client = await wiring.temporal_client(settings)
    database = Database(settings)
    try:
        while True:
            try:
                handed_on = await dispatch_once(
                    client, database, task_queue=settings.temporal_task_queue
                )
            except Exception:
                # Temporal or the database is unreachable: nothing was marked,
                # so the next pass retries the same events.
                logger.exception("relay_pass_failed")
                handed_on = 0
            if handed_on < BATCH_SIZE:
                await asyncio.sleep(poll_interval)
    finally:
        database.dispose()
