"""CreateTask and UpdateTask: where a Task lands in its status list, and its events."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from personal.core.events.ports import EventsUnavailable
from personal.core.work import clock
from personal.core.work.contracts import PatchedTaskUpdateRequest, TaskCreateRequest
from personal.core.work.handlers import CreateTask, ListTasks, UpdateTask
from personal.infra.db import Database
from personal.infra.models import DomainEvent, Project, User
from personal.infra.repo import (
    EventLogRepository,
    ProjectRepository,
    TagRepository,
    TaskRepository,
    UserRepository,
)
from tests.helpers import RecordingPublisher, count_rows


@pytest.fixture
def user(session: Session) -> User:
    return UserRepository(session).create(username="task-user", password_hash="hash")


@pytest.fixture
def project(session: Session, user: User) -> Project:
    return ProjectRepository(session).save(Project(user_id=user.id, name="Planning"))


def _create(session: Session, user: User, project: Project, title: str, status: str) -> UUID:
    request = TaskCreateRequest(title=title, project=project.id, status=status)
    handler = CreateTask(
        ProjectRepository(session), TaskRepository(session), TagRepository(session), user
    )
    return handler.execute(request).id


def _update(
    session: Session,
    user: User,
    task_id: UUID,
    publisher: RecordingPublisher | None = None,
    **fields: object,
) -> None:
    request = PatchedTaskUpdateRequest.model_validate(fields)
    handler = UpdateTask(
        ProjectRepository(session),
        TaskRepository(session),
        TagRepository(session),
        EventLogRepository(session),
        publisher or RecordingPublisher(),
        user,
    )
    handler.execute(task_id, request)


def _titles(session: Session, user: User, project: Project, status: str) -> list[str]:
    tasks = ListTasks(TaskRepository(session), user).execute(project_id=project.id)
    return [task.title for task in tasks if task.status == status]


def test_a_task_marked_done_leads_the_done_list(
    session: Session, user: User, project: Project
) -> None:
    first = _create(session, user, project, "First", "Todo")
    second = _create(session, user, project, "Second", "Todo")

    _update(session, user, first, status="Zrobione")
    _update(session, user, second, status="Zrobione")

    assert _titles(session, user, project, "Zrobione") == ["Second", "First"]


def test_a_task_created_done_leads_the_done_list(
    session: Session, user: User, project: Project
) -> None:
    _create(session, user, project, "Older", "Zrobione")
    _create(session, user, project, "Newer", "Zrobione")

    assert _titles(session, user, project, "Zrobione") == ["Newer", "Older"]


def test_an_explicit_position_in_the_done_list_is_kept(
    session: Session, user: User, project: Project
) -> None:
    _create(session, user, project, "Done", "Zrobione")
    moved = _create(session, user, project, "Moved", "Todo")

    _update(session, user, moved, status="Zrobione", position=1)

    assert _titles(session, user, project, "Zrobione") == ["Done", "Moved"]


def test_a_reopened_task_joins_the_end_of_its_list(
    session: Session, user: User, project: Project
) -> None:
    _create(session, user, project, "Open", "Todo")
    reopened = _create(session, user, project, "Reopened", "Zrobione")

    _update(session, user, reopened, status="Todo")

    assert _titles(session, user, project, "Todo") == ["Open", "Reopened"]


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def _events(session: Session, user: User) -> list[DomainEvent]:
    return EventLogRepository(session).list_for_user(user=user)


def test_a_status_change_records_one_task_status_changed(
    session: Session, user: User, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)
    task_id = _create(session, user, project, "Ship", "Todo")

    publisher = RecordingPublisher()

    _update(session, user, task_id, publisher, title="  ship it ", status="Zrobione")

    [event] = _events(session, user)
    assert publisher.published == [event.id]
    assert (event.type, event.aggregate_type, event.aggregate_id) == (
        "task.status_changed",
        "task",
        task_id,
    )
    assert event.occurred_at == NOW
    assert event.payload == {
        "task": {"id": str(task_id), "title": "Ship it"},
        "project": {"id": str(project.id), "name": "Planning"},
        "from_status": "Todo",
        "to_status": "Zrobione",
        "completed": True,
    }


def test_a_move_out_of_the_terminal_status_is_not_completed(
    session: Session, user: User, project: Project
) -> None:
    task_id = _create(session, user, project, "Reopen", "Zrobione")

    _update(session, user, task_id, status="Todo")

    [event] = _events(session, user)
    assert (event.payload["from_status"], event.payload["completed"]) == ("Zrobione", False)


def test_a_move_to_another_project_records_an_event(
    session: Session, user: User, project: Project
) -> None:
    other = ProjectRepository(session).save(Project(user_id=user.id, name="Later"))
    task_id = _create(session, user, project, "Move", "Todo")

    _update(session, user, task_id, project=other.id)

    [event] = _events(session, user)
    assert event.payload["project"] == {"id": str(other.id), "name": "Later"}
    assert (event.payload["from_status"], event.payload["to_status"]) == ("Todo", "Todo")


@pytest.mark.parametrize(
    "fields",
    [{"title": "Renamed"}, {"status": "Todo"}, {"position": 0}, {"description": "More"}],
)
def test_an_edit_that_keeps_status_and_project_records_nothing(
    session: Session, user: User, project: Project, fields: dict[str, Any]
) -> None:
    task_id = _create(session, user, project, "Stay", "Todo")
    publisher = RecordingPublisher()

    _update(session, user, task_id, publisher, **fields)

    assert _events(session, user) == []
    assert publisher.published == []


def test_a_change_whose_event_cannot_be_published_is_refused(database: Database) -> None:
    with database.transaction() as session:
        user = UserRepository(session).create(username="offline", password_hash="hash")
        project = ProjectRepository(session).save(Project(user_id=user.id, name="Planning"))
        task_id = _create(session, user, project, "Ship", "Todo")

    with pytest.raises(EventsUnavailable), database.transaction() as session:
        owner = UserRepository(session).get_by_username("offline")
        assert owner is not None
        _update(session, owner, task_id, RecordingPublisher(EventsUnavailable()), status="Zrobione")

    with database.transaction() as session:
        assert count_rows(session, DomainEvent) == 0
        task = TaskRepository(session).find(task_id, user=user)
        assert task is not None and task.status == "Todo"


def test_a_rolled_back_change_leaves_no_event(database: Database) -> None:
    with database.transaction() as session:
        user = UserRepository(session).create(username="rollback", password_hash="hash")
        project = ProjectRepository(session).save(Project(user_id=user.id, name="Planning"))
        task_id = _create(session, user, project, "Ship", "Todo")

    with pytest.raises(RuntimeError), database.transaction() as session:
        owner = UserRepository(session).get_by_username("rollback")
        assert owner is not None
        _update(session, owner, task_id, status="Zrobione")
        assert count_rows(session, DomainEvent) == 1
        raise RuntimeError("the request failed after the change")

    with database.transaction() as session:
        assert count_rows(session, DomainEvent) == 0
        task = TaskRepository(session).find(task_id, user=user)
        assert task is not None and task.status == "Todo"
