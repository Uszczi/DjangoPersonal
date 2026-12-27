from functools import partial
from uuid import UUID

from personal.core.events import log as event_log
from personal.core.events.contracts import ProjectRef, TaskRef, TaskStatusChanged
from personal.core.events.ports import EventPublisher
from personal.core.shared.errors import DomainError, NotFound
from personal.core.shared.patch import apply_provided
from personal.core.work import clock
from personal.core.work.contracts import PatchedTaskUpdateRequest, TaskCreateRequest
from personal.infra.models import Project as ProjectModel
from personal.infra.models import Task as TaskModel
from personal.infra.models import User
from personal.infra.repo import (
    EventLogRepository,
    ProjectRepository,
    TagRepository,
    TaskHasTimeEntries,
    TaskRepository,
)

from .projects import _resolve_project
from .tags import resolve_tags


def _get_task(repository: TaskRepository, task_id: UUID, *, user: User) -> TaskModel:
    task = repository.find(task_id, user=user)
    if task is None:
        raise NotFound("Task not found.")
    return task


def _resolve_task(
    repository: TaskRepository, task_id: UUID | None, *, user: User
) -> TaskModel | None:
    """Resolve a task referenced by another payload, or ``None`` when omitted."""
    if task_id is None:
        return None
    task = repository.find(task_id, user=user)
    if task is None:
        raise DomainError("Invalid task ID.")
    return task


def _resolve_status(project: ProjectModel, status: str | None) -> str:
    """The status a task should carry, defaulting to the project's first one."""
    if status is None:
        return project.first_status
    if status not in project.project_statuses:
        raise DomainError("Invalid status for this project.")
    return status


def _order_tasks(tasks: list[TaskModel]) -> list[TaskModel]:
    """Order tasks by their status order, then position, then id.

    Status order comes from each project's own ``project_statuses`` list, so
    it is read in Python rather than in the database.
    """
    return sorted(
        tasks,
        key=lambda task: (
            task.project.status_index(task.status),
            task.position,
            task.id,
        ),
    )


class ListTasks:
    """List tasks, scoped to one project, the inbox, or every project."""

    def __init__(self, tasks: TaskRepository, user: User):
        self.tasks = tasks
        self.user = user

    def execute(
        self, project_id: UUID | None = None, all_projects: bool = False
    ) -> list[TaskModel]:
        if all_projects:
            tasks = self.tasks.list_all(user=self.user)
        elif project_id is None:
            tasks = self.tasks.list_inbox(user=self.user)
        else:
            tasks = self.tasks.list_for_project(project_id, user=self.user)
        return _order_tasks(tasks)


class CreateTask:
    """Create a task, defaulting to the inbox project."""

    def __init__(
        self,
        projects: ProjectRepository,
        tasks: TaskRepository,
        tags: TagRepository,
        user: User,
    ):
        self.projects = projects
        self.tasks = tasks
        self.tags = tags
        self.user = user

    def execute(self, data: TaskCreateRequest) -> TaskModel:
        project = (
            self.projects.get_inbox(user=self.user)
            if data.project is None
            else _resolve_project(self.projects, data.project, user=self.user)
        )

        status = _resolve_status(project, data.status)
        tags = resolve_tags(self.tags, data.tags, user=self.user)
        position = (
            data.position
            if data.position is not None
            else self.tasks.next_position(project=project, status=status)
        )
        task = self.tasks.create(
            title=data.title,
            description=data.description,
            project=project,
            status=status,
            position=position,
            tags=tags,
        )
        if data.position is None and project.is_terminal(status):
            self.tasks.reorder(task, index=0)
        return task


class UpdateTask:
    """Apply a partial update to a task.

    A move to another status or Project records ``task.status_changed`` in the
    event log, in the same unit of work as the change (either both commit or
    neither does), and starts its delivery through ``publisher``.
    """

    def __init__(
        self,
        projects: ProjectRepository,
        tasks: TaskRepository,
        tags: TagRepository,
        events: EventLogRepository,
        publisher: EventPublisher,
        user: User,
    ):
        self.projects = projects
        self.tasks = tasks
        self.tags = tags
        self.events = events
        self.publisher = publisher
        self.user = user

    def execute(self, task_id: UUID, data: PatchedTaskUpdateRequest) -> TaskModel:
        task = _get_task(self.tasks, task_id, user=self.user)

        old_project_id = task.project.id
        old_status = task.status

        apply_provided(
            data,
            task,
            resolve={
                "project": partial(_resolve_project, self.projects, user=self.user),
                "tags": partial(resolve_tags, self.tags, user=self.user),
            },
        )

        if task.status not in task.project.project_statuses:
            raise DomainError("Invalid status for this project.")

        provided_position = data.position
        # Compared through the relationship: ``project_id`` only follows a
        # reassigned ``project`` once the change is flushed.
        project_changed = task.project.id != old_project_id
        status_changed = task.status != old_status

        if provided_position is None and status_changed and task.is_done:
            # The most recently finished Tasks lead their done list.
            self.tasks.reorder(task, index=0)
        elif provided_position is not None or project_changed or status_changed:
            self.tasks.reorder(task, index=provided_position)

        task = self.tasks.save(task)
        if status_changed or project_changed:
            # After the save: the mapper events normalize the title on flush,
            # and the event carries the title as stored.
            event = TaskStatusChanged(
                task=TaskRef(id=task.id, title=task.title),
                project=ProjectRef(id=task.project.id, name=task.project.name),
                from_status=old_status,
                to_status=task.status,
                completed=task.is_done,
            )
            event_log.record(self.events, self.publisher, event, user=self.user, at=clock.now())
        return task


class DeleteTask:
    """Delete a task, refusing when time has been recorded against it."""

    def __init__(self, tasks: TaskRepository, user: User):
        self.tasks = tasks
        self.user = user

    def execute(self, task_id: UUID) -> None:
        task = _get_task(self.tasks, task_id, user=self.user)
        try:
            self.tasks.delete(task)
        except TaskHasTimeEntries as error:
            raise DomainError("A task with recorded time entries cannot be deleted.") from error
