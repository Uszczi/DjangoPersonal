# 0002: Domain events through a transactional outbox, delivered by Temporal

Status: accepted, 2026-12-27. The relay is superseded by ADR 0004: the use case starts the workflow itself.

## Context

Webhooks (`.scratch/domain-events-webhooks/spec.md`) send a user's Domain events, starting with `task.status_changed`, to HTTPS endpoints the user registers. The change happens in a database transaction. The delivery is an HTTP call to a server we don't control, which may be slow, down for hours, or gone for good.

Sending from the request is a dual write: the database commit and the HTTP call can't be atomic. Send first and roll back, and the receiver hears about a change that never happened. Commit first and crash before sending, and the event is lost. A request also must not wait 10 seconds on someone else's server, or retry it for a day.

Retrying a delivery for 24 hours with backoff has to survive restarts and deploys. It also has to be visible: which Delivery is waiting, how many attempts it has made, what the last error was.

## Decision

**Transactional outbox.** The use case appends the Domain event to the `domain_events` table in the same unit of work as the change (`EventLogRepository.append`, flush only). Both commit or neither does. The table is append-only: rows are never updated except `dispatched_at`, and never deleted except with their user.

**Relay.** A separate process polls for events with `dispatched_at IS NULL` (a partial index serves this query). On Postgres it uses `FOR UPDATE SKIP LOCKED`, so several relays can run. It hands each event to Temporal and then sets `dispatched_at`.

**Temporal for delivery.** Each event starts one workflow, `DeliverEvent`, with workflow id `event-<event id>` and a reuse policy that rejects a duplicate id. Its activities create the Deliveries and send them, and Temporal's retry policy drives the backoff (1 s doubling to 1 h, 24 h in total).

If the relay crashes after starting the workflow but before marking the event, the next start is rejected as already started and the relay just marks it. Delivery is therefore at-least-once with exactly one workflow per event. Receivers deduplicate by the event id, which the `webhook-id` header carries.

Temporal was chosen over a task queue (Celery, RQ, Dramatiq):

- **Durable retries.** A 24-hour schedule with backoff is the workflow's retry policy. It survives worker restarts without a scheduler or a dead-letter queue of our own.
- **Visibility.** Each event's workflow history in the Temporal UI shows every attempt and its error.
- **Idempotent start.** The workflow id is the dedup key, so the relay needs no bookkeeping of its own to avoid double delivery.

## Consequences

- Recording an event needs no Temporal. Without `TEMPORAL_ADDRESS` events accumulate undispatched, so local development and the test suite run without a Temporal server.
- The deployment gains services: the Temporal server (with its own database in the existing Postgres), its UI on loopback, a worker and the relay.
- An event reaches a receiver after the relay's poll interval (about a second) plus the workflow start, not instantly.
- `aggregate_id` has no foreign key: an event outlives the row it describes, and different event types point at different tables.
- The event log grows without bound. Retention is out of scope for now.
