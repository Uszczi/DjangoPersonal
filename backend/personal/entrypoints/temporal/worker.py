"""The worker process: polls the task queue and runs workflows and activities."""

from temporalio.client import Client
from temporalio.worker import Worker

from personal import wiring
from personal.infra.db import Database
from personal.settings import Settings

from .activities import EventActivities
from .workflows import DeliverEvent


def build_worker(client: Client, database: Database, *, task_queue: str) -> Worker:
    activities = EventActivities(database)
    return Worker(
        client,
        task_queue=task_queue,
        workflows=[DeliverEvent],
        activities=[activities.load_event, activities.announce_event],
    )


async def run(settings: Settings) -> None:
    client = await wiring.temporal_client(settings)
    database = Database(settings)
    try:
        await build_worker(client, database, task_queue=settings.temporal_task_queue).run()
    finally:
        database.dispose()
