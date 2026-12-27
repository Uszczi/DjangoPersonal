# 0004: Start event delivery from the use case, no relay

Status: accepted, 2026-12-27. Supersedes the relay part of ADR 0002.

## Context

ADR 0002 handed each recorded Domain event to Temporal through a relay. The relay was a process of its own that polled `domain_events` for undispatched rows every second, started `DeliverEvent` for each one and marked them dispatched. Temporal already gives us durable, deduplicated workflow starts. The relay added a service to run and monitor (with a lag metric and an alert in the spec), polling, a `dispatched_at` column with a partial index, and `FOR UPDATE SKIP LOCKED` bookkeeping, all to bridge a dual write that can be closed another way.

## Decision

**The use case starts the workflow itself, before its unit of work commits.** `log.record` appends the event to `domain_events` (flush only, as before), then calls the `EventPublisher` port (`core/events/ports.py`). `TemporalEventPublisher` (`infra/temporal.py`) starts `DeliverEvent` under the id `event-<event id>` with `REJECT_DUPLICATE`, then the request goes on and commits.

**The workflow waits for the commit.** Its first step, `load_event`, reads the event's row and returns `None` while the row is not committed yet. The workflow looks again after a growing pause (about two minutes in all). If the row never appears, the change rolled back and the workflow ends without delivering anything. A database error is still an error and is retried like any other step.

**No start, no change.** If Temporal cannot be reached within 5 seconds, the publisher raises `EventsUnavailable` (503) and the change rolls back with the event. The caller can retry, and with an `Idempotency-Key` a 5xx frees the key.

Every outcome is consistent:

| What happens | Result |
| --- | --- |
| Start fails | Nothing commits; the request answers 503. |
| Start succeeds, commit succeeds | Delivered once; a second start for the same id is rejected. |
| Start succeeds, commit fails or the request rolls back | The workflow finds no event and ends; nothing is sent. |

The table stays the source of truth for an event's envelope, so a workflow can never send an event that was not committed.

## Consequences

- One process fewer: no relay, no `just relay`, no relay lag metric or alert. The `dispatched_at` column and its index are dropped (migration 0029).
- Temporal becomes a dependency of the writes that record an event (today a Task's status or Project change, through the API and the MCP server). While it is down, those writes answer 503. Every other write is unaffected, and the API starts without Temporal because the publisher connects on first use.
- Without `TEMPORAL_ADDRESS` (local development, the tests) the `UndeliveredEventPublisher` is used: events are recorded and never delivered. Unlike under the relay, nothing picks them up later.
- A request that records an event takes one extra round trip to Temporal before its commit.
- The sync use cases reach the async Temporal client through `anyio.from_thread.run`, so the publisher works only from an anyio worker thread (FastAPI's threadpool, the MCP tools' `anyio.to_thread`). The client is bound to the event loop that first connected it, so each app or process builds its own publisher (`wiring.event_publisher`).
