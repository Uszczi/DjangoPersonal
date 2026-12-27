"""The workflows: deterministic orchestration, no I/O.

Temporal rebuilds a workflow after a crash by replaying its code against the
recorded history, so the code must make the same decisions every time: no
clock, randomness, network or database here (``workflow.now()``,
``workflow.sleep()`` and activities instead). The SDK runs this module in a
sandbox that enforces it; the imports below are passed through because they are
only references to the activities and a constant.
"""

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from personal.infra.temporal import DELIVER_EVENT_WORKFLOW

    from .activities import EventActivities

#: How a failing step is retried: after 1 s, then twice as long each time up to
#: an hour between attempts, giving up 24 hours after the first.
DELIVERY_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(hours=1),
)
DELIVERY_DEADLINE = timedelta(hours=24)
#: One attempt's budget; a hung attempt is retried after this.
ATTEMPT_TIMEOUT = timedelta(seconds=30)
#: The pauses before each new look for an event whose unit of work has not
#: committed yet: about two minutes in all, far longer than any request.
COMMIT_WAIT = tuple(timedelta(seconds=s) for s in (0, 1, 2, 4, 8, 15, 30, 60))


@workflow.defn(name=DELIVER_EVENT_WORKFLOW)
class DeliverEvent:
    """Deliver one Domain event; started by the use case as ``event-<event id>``."""

    @workflow.run
    async def run(self, event_id: str) -> dict[str, Any] | None:
        envelope = await self._committed_envelope(event_id)
        if envelope is None:
            # The change that recorded the event rolled back: nothing to send.
            workflow.logger.info("event_not_committed id=%s", event_id)
            return None
        return await workflow.execute_activity_method(
            EventActivities.announce_event,
            envelope,
            start_to_close_timeout=ATTEMPT_TIMEOUT,
            schedule_to_close_timeout=DELIVERY_DEADLINE,
            retry_policy=DELIVERY_RETRY_POLICY,
        )

    async def _committed_envelope(self, event_id: str) -> dict[str, Any] | None:
        for pause in COMMIT_WAIT:
            if pause:
                await workflow.sleep(pause)
            envelope: dict[str, Any] | None = await workflow.execute_activity_method(
                EventActivities.load_event,
                event_id,
                start_to_close_timeout=ATTEMPT_TIMEOUT,
                schedule_to_close_timeout=DELIVERY_DEADLINE,
                retry_policy=DELIVERY_RETRY_POLICY,
            )
            if envelope is not None:
                return envelope
        return None
