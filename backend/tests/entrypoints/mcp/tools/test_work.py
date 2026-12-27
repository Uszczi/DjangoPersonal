"""The work tools: projects, tasks, time entries and the timer."""

from sqlalchemy.orm import Session

from personal.infra.models import User
from personal.infra.repo import EventLogRepository
from tests.entrypoints.mcp.helpers import call


def test_partial_update_tools_change_only_the_given_fields(mcp_user: User) -> None:
    project = call("create_project", name="Garden", description="Vegetables")
    task = call("create_task", title="Water", project_id=project["id"])
    entry = call("create_time_entry", task_id=task["id"], date="2026-10-01", duration_minutes=30)

    updated = call("update_project", project_id=project["id"], name="Orchard")
    assert updated["description"] == "Vegetables"

    moved = call("update_time_entry", entry_id=entry["id"], duration_minutes=45)
    assert moved["task_id"] == task["id"]
    assert moved["title"] == ""


def test_timer_tools(mcp_user: User) -> None:
    task = call("create_task", title="Write")

    started = call("start_timer", task_id=task["id"])
    assert started["entry"]["task_id"] == task["id"]
    assert call("get_timer")["entry"]["id"] == started["entry"]["id"]

    stopped = call("stop_timer")
    assert stopped["entry"]["end"] is not None
    assert call("get_timer")["entry"] is None


def test_timer_tool_takes_a_limit(mcp_user: User) -> None:
    task = call("create_task", title="Focus")

    started = call("start_timer", task_id=task["id"], duration_minutes=25)

    assert started["entry"]["planned_end"] is not None


def test_task_comment_tools(mcp_user: User) -> None:
    task = call("create_task", title="Review")

    comment = call("add_task_comment", task_id=task["id"], body=" Looks good ")
    assert comment["body"] == "Looks good"
    assert comment["attachments"] == []

    call("update_task_comment", comment_id=comment["id"], body="Ship it")
    assert [c["body"] for c in call("list_task_comments", task_id=task["id"])] == ["Ship it"]

    assert call("delete_task_comment", comment_id=comment["id"]) == "deleted"
    assert call("list_task_comments", task_id=task["id"]) == []


def test_tag_tools(mcp_user: User) -> None:
    tag = call("create_tag", name="Pilne")
    task = call("create_task", title="Call", tag_ids=[tag["id"]])
    assert task["tags"] == [tag["id"]]
    assert [item["name"] for item in call("list_tags")] == ["Pilne"]

    assert call("update_tag", tag_id=tag["id"], color="#3d6fb6")["name"] == "Pilne"
    assert call("update_task", task_id=task["id"], tag_ids=[])["tags"] == []
    assert call("delete_tag", tag_id=tag["id"]) == "deleted"


def test_update_task_records_the_status_change(mcp_user: User, session: Session) -> None:
    task = call("create_task", title="Deploy")

    call("update_task", task_id=task["id"], status="Zrobione")

    [event] = EventLogRepository(session).list_for_user(user=mcp_user)
    session.rollback()
    assert event.type == "task.status_changed"
    assert event.payload["task"]["id"] == task["id"]
    assert (event.payload["to_status"], event.payload["completed"]) == ("Zrobione", True)
