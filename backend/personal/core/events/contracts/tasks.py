from typing import ClassVar
from uuid import UUID

from personal.core.shared.base import BaseModel

from .base import EventData


class TaskRef(BaseModel):
    id: UUID
    title: str


class ProjectRef(BaseModel):
    id: UUID
    name: str


class TaskStatusChanged(EventData):
    """A Task moved from one status to another, or to another Project.

    ``project`` is the Project the Task is in now; ``from_status`` may belong
    to the one it left. ``completed`` says whether ``to_status`` is the
    Project's terminal status, so a receiver tells "done" from any other move
    without calling back.
    """

    type: ClassVar[str] = "task.status_changed"
    aggregate_type: ClassVar[str] = "task"

    task: TaskRef
    project: ProjectRef
    from_status: str
    to_status: str
    completed: bool

    @property
    def aggregate_id(self) -> UUID:
        return self.task.id
