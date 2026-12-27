"""The workflows: deterministic orchestration, no I/O.

Temporal rebuilds a workflow after a crash by replaying its code against the
recorded history, so the code must make the same decisions every time: no
clock, randomness, network or database here (``workflow.now()`` and activities
instead). The SDK runs this module in a sandbox that enforces it; the imports
below are passed through because they are only references to the activities.
"""

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .activities import EventActivities

#: How a failing delivery step is retried: after 1 s, then twice as long each
#: time up to an hour between attempts, giving up 24 hours after the first.
DELIVERY_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(hours=1),
)
DELIVERY_DEADLINE = timedelta(hours=24)
#: One attempt's budget; a hung attempt is retried after this.
ATTEMPT_TIMEOUT = timedelta(seconds=30)


@workflow.defn
class DeliverEvent:
    """Deliver one Domain event; started by the relay as ``event-<event id>``."""

    @workflow.run
    async def run(self, event_id: str) -> dict[str, Any]:
        return await workflow.execute_activity_method(
            EventActivities.announce_event,
            event_id,
            start_to_close_timeout=ATTEMPT_TIMEOUT,
            schedule_to_close_timeout=DELIVERY_DEADLINE,
            retry_policy=DELIVERY_RETRY_POLICY,
        )
