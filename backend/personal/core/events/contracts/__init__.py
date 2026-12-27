"""Wire contract for Domain events: the envelope and every event's payload."""

from .base import EventData
from .envelope import EventEnvelope
from .tasks import ProjectRef, TaskRef, TaskStatusChanged

__all__ = ["EventData", "EventEnvelope", "ProjectRef", "TaskRef", "TaskStatusChanged"]
