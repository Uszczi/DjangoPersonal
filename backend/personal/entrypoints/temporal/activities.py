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

from personal import wiring
from personal.core.events.handlers import GetEventEnvelope
from personal.core.shared.errors import NotFound
from personal.infra.db import Database

logger = logging.getLogger(__name__)


class EventActivities:
    """Activities bound to the worker's ``Database`` (one per process)."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def _envelope(self, event_id: UUID) -> dict[str, Any] | None:
        with self.database.transaction() as session:
            try:
                envelope = GetEventEnvelope(wiring.event_log_repository(session)).execute(event_id)
            except NotFound:
                return None
            return envelope.model_dump(mode="json")

    @activity.defn(name="load_event")
    async def load_event(self, event_id: str) -> dict[str, Any] | None:
        """The event's envelope, or ``None`` while its unit of work has not committed.

        The use case starts the workflow before its commit (ADR 0004), so a
        missing row is an answer, not an error: the workflow asks again for a
        while and then concludes the change was rolled back. A database error
        still raises and is retried.
        """
        return await asyncio.to_thread(self._envelope, UUID(event_id))

    @activity.defn(name="announce_event")
    async def announce_event(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """Log that the event reached the worker and return the body a receiver will get.

        A stand-in for the real delivery (planning and sending to Webhooks,
        issues 02 and 03).
        """
        info = activity.info()
        logger.info(
            "event_received id=%s type=%s attempt=%s workflow_id=%s",
            envelope["id"],
            envelope["type"],
            info.attempt,
            info.workflow_id,
        )
        return envelope
