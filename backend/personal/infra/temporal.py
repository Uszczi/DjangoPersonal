"""Starting the delivery of Domain events on Temporal: the ``EventPublisher`` port.

The use cases are synchronous and run in worker threads (FastAPI's threadpool,
the MCP server's ``anyio.to_thread``); the Temporal client is async and bound to
the event loop it connected on. :meth:`TemporalEventPublisher.publish` therefore
hands the start to that loop with ``anyio.from_thread.run`` and waits for it,
inside the caller's unit of work (ADR 0004).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import UUID

import anyio
import anyio.from_thread
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from personal.core.events.ports import EventsUnavailable

logger = logging.getLogger(__name__)

#: The delivery workflow's registered name (``entrypoints/temporal/workflows.py``).
DELIVER_EVENT_WORKFLOW = "DeliverEvent"
#: How long a request waits for Temporal before it refuses the change.
START_TIMEOUT_SECONDS = 5.0


def workflow_id(event_id: UUID) -> str:
    """The event's workflow id: Temporal's deduplication key for it."""
    return f"event-{event_id}"


async def start_delivery(client: Client, event_id: UUID, *, task_queue: str) -> bool:
    """Start the event's workflow; ``False`` if it had already been started.

    The id reuse policy rejects a second start for the same event, even after
    the first run finished, so there is exactly one workflow per event.
    """
    try:
        await client.start_workflow(
            DELIVER_EVENT_WORKFLOW,
            str(event_id),
            id=workflow_id(event_id),
            task_queue=task_queue,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
            rpc_timeout=timedelta(seconds=START_TIMEOUT_SECONDS),
        )
    except WorkflowAlreadyStartedError:
        return False
    return True


class TemporalEventPublisher:
    """Starts ``DeliverEvent`` for each recorded event; one per process (or app).

    Connects on first use, so the process starts while Temporal is down and
    only the writes that record an event are refused until it is back.
    """

    def __init__(self, connect: Callable[[], Awaitable[Client]], *, task_queue: str) -> None:
        self._connect = connect
        self._task_queue = task_queue
        self._client: Client | None = None
        self._lock = asyncio.Lock()

    async def _get_client(self) -> Client:
        async with self._lock:
            if self._client is None:
                self._client = await self._connect()
            return self._client

    async def _start(self, event_id: UUID) -> bool:
        with anyio.fail_after(START_TIMEOUT_SECONDS):
            client = await self._get_client()
            return await start_delivery(client, event_id, task_queue=self._task_queue)

    def publish(self, event_id: UUID) -> None:
        try:
            started = anyio.from_thread.run(self._start, event_id)
        except Exception as error:
            logger.exception("event_publish_failed id=%s", event_id)
            raise EventsUnavailable() from error
        logger.info("event_published id=%s started=%s", event_id, started)


class UndeliveredEventPublisher:
    """Without ``TEMPORAL_ADDRESS``: the event stays in the log and nothing delivers it.

    Local development and the test suite run this way, without a Temporal server.
    """

    def publish(self, event_id: UUID) -> None:
        logger.info("event_not_delivered id=%s reason=temporal_not_configured", event_id)
