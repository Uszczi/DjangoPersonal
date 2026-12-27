# 01 — Event log and `task.status_changed`

Status: in-review
Blocked by: —

Spec: `../spec.md` (Event log, Recording, ADR)

## What to build

The append-only `domain_events` table and its `EventLogRepository` (`append`, plus the relay's
`claim_undispatched` / `mark_dispatched`), an Alembic revision, and the `core/events/` contracts
for the envelope and the `task.status_changed` payload. `UpdateTask` gets the event log through
its constructor and appends exactly one `task.status_changed` when the status (or the Project)
actually changes — inside the same transaction, so the API and MCP both get it. `wiring` supplies
the repository; the router and the MCP tool pass it in. Record ADR 0002 (transactional outbox +
Temporal).

## Acceptance

- A PATCH that changes a Task's status records one event with `from_status`, `to_status`,
  `completed`, task id/title, project id/name; a PATCH that doesn't records none (router test).
- A change made through the MCP `update_task` tool records the same event.
- A rolled-back request leaves no event.
- Repository tests for claim/mark; deleting a user deletes their events.
- `just check` green.

## What you learn

Transactional outbox: why the event is written in the same transaction as the change instead of
being sent from the request (the dual-write problem).
