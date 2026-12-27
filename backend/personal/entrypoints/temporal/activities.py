"""The activities: the only workflow steps allowed to do I/O.

Temporal records an activity's result in the workflow history, so a replay
after a crash reuses it instead of running the activity again; a failed
activity is retried by its retry policy. Activities are async, but the database
layer is synchronous: database work runs in a worker thread
(``asyncio.to_thread``) through the same ``Database`` the API uses, one
transaction per call.
"""

import asyncio
import logging
from typing import Any
from uuid import UUID

from temporalio import activity
from temporalio.exceptions import ApplicationError

from personal import wiring
from personal.core.events.contracts import EventEnvelope
from personal.core.events.handlers import GetEventEnvelope
from personal.core.shared.errors import NotFound
from personal.infra.db import Database

logger = logging.getLogger(__name__)


class EventActivities:
    """Activities bound to the worker's ``Database`` (one per process)."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def _envelope(self, event_id: UUID) -> EventEnvelope:
        with self.database.transaction() as session:
            return GetEventEnvelope(wiring.event_log_repository(session)).execute(event_id)

    @activity.defn(name="announce_event")
    async def announce_event(self, event_id: str) -> dict[str, Any]:
        """Load the event's envelope and log that it reached the worker.

        A stand-in for the real delivery (planning and sending to Webhooks,
        issues 02 and 03); it already returns the body a receiver will get.
        """
        try:
            envelope = await asyncio.to_thread(self._envelope, UUID(event_id))
        except NotFound as error:
            # Retrying cannot make a missing event appear.
            raise ApplicationError(str(error), non_retryable=True) from error
        info = activity.info()
        logger.info(
            "event_received id=%s type=%s attempt=%s workflow_id=%s",
            envelope.id,
            envelope.type,
            info.attempt,
            info.workflow_id,
        )
        return envelope.model_dump(mode="json")
