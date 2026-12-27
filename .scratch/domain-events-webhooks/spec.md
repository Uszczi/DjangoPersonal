# Domain events and Webhooks

Status: ready-for-agent

## Problem Statement

Everything that happens in DjangoPersonal stays inside DjangoPersonal. When I move a Task to its Project's terminal status, nothing outside the app learns of it. I can't post it to a Discord channel, log it in a script of my own, or start some other automation. The only way out is polling the API, which is wasteful and always late.

The system also has no record of what happened, only the current state. When a Task's status changed, and from what to what, is gone as soon as the row is updated.

## Solution

DjangoPersonal records each meaningful change as a **Domain event** in an append-only event log. It writes the event in the same transaction as the change, so the two can never disagree.

A user can register **Webhooks**: an HTTPS URL that should receive their events. For each event, the system makes one **Delivery** per matching Webhook: a signed HTTP POST following the Standard Webhooks convention. If the receiver is down, the system keeps retrying with growing pauses for up to a day. The retries survive a restart or deploy of the server, because a Temporal workflow drives each delivery. A receiver that answers `410 Gone` gets its Webhook switched off. The user can see every Delivery, its attempts and the last error.

The first event is `task.status_changed`: a Task moved from one Project status to another, and the payload says whether it reached the terminal status. The event log, relay and delivery pipeline are generic, so a later event type only needs to be recorded.

## User Stories

1. As a user, I want to register a Webhook with an HTTPS URL, so that another system learns about changes in my account without polling.
2. As a user, I want the Webhook's signing secret shown to me exactly once, when I create it, so that only I and my receiver know it.
3. As a user, I want to give a Webhook an optional description, so that I remember what each one feeds.
4. As a user, I want to list my Webhooks, so that I can see where my events go.
5. As a user, I want to see one Webhook's details (URL, description, whether it is active, when it was created) without its secret, so that the secret is never exposed again.
6. As a user, I want to change a Webhook's URL or description, so that I can repoint it without making a new secret.
7. As a user, I want to switch a Webhook off and on again, so that I can pause deliveries without losing its configuration.
8. As a user, I want to delete a Webhook, so that no more events are sent to that URL.
9. As a user, I want a Webhook to receive an event when one of my Tasks changes status, so that my automation can react to it.
10. As a user, I want the event to say which Task and Project it is about, the status before and after, and whether the new status is the Project's terminal status, so that my receiver can tell "completed" from any other move without calling back.
11. As a user, I want events from the MCP server to be delivered the same way as events from the web and mobile apps, so that changes made by my AI assistant trigger the same automations.
12. As a user, I want no event when a Task is edited without its status changing, so that my receiver is not flooded.
13. As a user, I want only my own events sent to my Webhooks, so that no one else's data reaches my endpoints.
14. As the owner of a receiver, I want each request signed with HMAC-SHA256 over its id, timestamp and body, so that I can reject forged requests.
15. As the owner of a receiver, I want the request timestamp in a header, so that I can reject replayed requests older than a few minutes.
16. As the owner of a receiver, I want a stable id on every event, the same on every retry of it, so that I can process each event once even when it arrives twice.
17. As the owner of a receiver, I want the event type, the moment it happened and its data in a documented JSON envelope, so that I can parse every event the same way.
18. As the owner of a receiver, I want failed deliveries retried with exponential backoff for up to 24 hours, so that a short outage on my side loses nothing.
19. As the owner of a receiver, I want to answer `410 Gone` to stop deliveries for good, so that a decommissioned endpoint is not hammered for a day.
20. As the owner of a receiver, I want a request to time out after 10 seconds, so that my slow endpoint counts as a failure rather than hanging the sender.
21. As a user, I want to list a Webhook's Deliveries, newest first, with their event type, state (pending, delivered, failed), number of attempts, last response status and last error, so that I can find out why my automation didn't fire.
22. As a user, I want a Delivery that gave up after 24 hours to show as failed, so that I know the event never arrived.
23. As a user, I want a Webhook pointing at a private or loopback address refused in production, so that a Webhook can't be used to reach the server's internal network.
24. As a developer, I want loopback URLs and plain HTTP allowed when the server runs in debug mode, so that I can point a Webhook at a receiver on my machine.
25. As a developer, I want a small TypeScript receiver example that verifies the signature and deduplicates by event id, so that I have a working reference for integrating.
26. As a developer, I want the change and its Domain event committed in one transaction, so that an event never describes a change that was rolled back and a committed change never lacks its event.
27. As a developer, I want a relay process that hands newly recorded events to Temporal, so that the request that caused the change never waits on delivery.
28. As a developer, I want the relay to be safe to crash and restart at any point, so that an event is never lost and never starts two delivery workflows.
29. As a developer, I want the Temporal workflow id derived from the event id, so that handing the same event to Temporal twice is a no-op.
30. As a developer, I want each delivery attempt recorded in the database by the activity that makes it, so that the Delivery list reflects the real state while retries are still going.
31. As a developer, I want the Temporal worker and the relay to run as their own services in Docker Compose, so that they scale and restart independently of the API.
32. As a developer, I want recording events to keep working with Temporal switched off (no `TEMPORAL_ADDRESS`), so that local development and the test suite don't need a Temporal server.
33. As an operator, I want metrics for deliveries by outcome, delivery latency, and the age of the oldest event not yet handed to Temporal, so that Grafana shows when the pipeline is stuck.
34. As an operator, I want an alert when the oldest waiting event is more than five minutes old, so that I learn about a dead relay before users do.
35. As an operator, I want the Temporal UI reachable only over the host's loopback, so that workflow history is not exposed to the internet.
36. As an operator, I want every delivery attempt logged with the event id, Webhook id, response status and `trace_id`, so that I can follow a delivery in Loki.
37. As a user, I want my Webhooks, Deliveries and Domain events deleted when I delete my account, so that nothing of mine is left behind.

## Implementation Decisions

**Vocabulary.** Add three terms to `GLOSSARY.md`:
- **Domain event** (Zdarzenie): an immutable record that something happened to a user's data.
- **Webhook**: a user's registered HTTPS endpoint that receives their Domain events.
- **Delivery** (Doręczenie): one Domain event sent to one Webhook, with its attempts.

Avoid "subscription" and "hook" for Webhook, and "notification" for Delivery.

**Event log (infra).**
- New append-only table `domain_events` with columns: UUIDv7 id (ADR 0001), user, type (e.g. `task.status_changed`), aggregate kind and id, JSON payload, `occurred_at` taken from `clock.now()`, and `dispatched_at` (null until the relay hands the event to Temporal). An index on undispatched events serves the relay.
- An `EventLogRepository` with `append` (flush only, like every repository) plus the relay's queries: claim undispatched events and mark them dispatched.
- Events are never updated except for `dispatched_at`, and never deleted except with their user.

**Recording (core).**
- `UpdateTask` receives the event log through its constructor, like any repository, and appends `task.status_changed` when, and only when, the status actually changes. The payload holds task id and title, project id and name, `from_status`, `to_status` and `completed` (whether `to_status` is the Project's terminal status).
- Recording happens inside the use case, so the API and MCP get it from the same code. `wiring` supplies the repository.
- Event payloads are defined as Pydantic contracts in a new `core/events/` feature, so the envelope stays typed and documented.

**Webhooks (core + HTTP).**
- New feature `core/webhooks/` with handlers to create, list, retrieve, partially update and delete Webhooks, and to list a Webhook's Deliveries.
- Table `webhooks`: id, user, url, description, secret, `is_active`, `created_at`.
- The secret is generated server-side in the Standard Webhooks `whsec_<base64>` format. Only the create response contains it; retrieve and list never return it.
- URL rule (a domain rule, in the handler): `https` only, and the host must not resolve to a loopback, private, link-local or reserved address. Both checks are relaxed when `DEBUG` is on.
- Delivery time re-checks the address: the URL is resolved again before connecting, which blocks DNS rebinding.
- REST resource `/api/v1/webhooks/` with operation ids `webhooks_list`, `webhooks_create`, `webhooks_retrieve`, `webhooks_partial_update` and `webhooks_destroy`, plus `/api/v1/webhooks/{id}/deliveries/` with `webhooks_deliveries_list` (paginated, newest first). All of them require `CurrentUser` and are per-user like every resource.
- Table `webhook_deliveries`: id, event, webhook, state (`pending` | `delivered` | `failed`), attempts, `last_status_code`, `last_error` (truncated), `last_attempt_at`, `delivered_at`. Unique on (event, webhook).
- The OpenAPI client is regenerated with `just generate-api`; no UI uses it in this spec.

**Wire format (Standard Webhooks).**
- `POST` with `Content-Type: application/json` and body `{"id", "type", "occurred_at", "data"}`, where `id` is the Domain event id.
- Headers: `webhook-id` (event id), `webhook-timestamp` (Unix seconds at send time) and `webhook-signature` in the form `v1,<base64 HMAC-SHA256(secret, "{id}.{timestamp}.{body}")>`.
- Any 2xx means delivered. `410` means the Webhook is switched off (`is_active = false`) and the Delivery is marked failed without further retries. Any other status, a timeout (10 s) or a connection error is retryable.

**Relay (transactional outbox).** *Superseded by ADR 0004: there is no relay. The use case starts the workflow before its commit, and the workflow waits for the event's row.*
- A long-running asyncio process (`python -m personal.entrypoints.relay`, `just relay`).
- It polls every second for undispatched events in small batches. It uses `FOR UPDATE SKIP LOCKED`, so several relays don't collide.
- For each event it starts the delivery workflow with workflow id `event-<event id>` and a reuse policy that rejects a duplicate id, then sets `dispatched_at`.
- If the relay crashes between start and mark, the retry's start is rejected as already started and the relay just marks the event. That makes delivery at-least-once, with a single workflow per event.
- Without `TEMPORAL_ADDRESS` the relay refuses to start, and events simply accumulate.

**Temporal workflow and worker.**
- A new entrypoint package `entrypoints/temporal/` holds the workflow, activities and worker (`just worker`). Like the other entrypoints, it reaches core only through `wiring`.
- Workflow `DeliverEvent(event_id)`:
  1. Activity `plan_deliveries` creates a `pending` Delivery row for each active Webhook of the event's user (idempotent thanks to the unique constraint) and returns their ids.
  2. The workflow then runs activity `send_delivery` for each one concurrently.
- `send_delivery` re-validates the URL, signs and sends with `httpx.AsyncClient`, and records the attempt (count, status, error) in its own transaction. It succeeds on 2xx, raises a non-retryable error on 410 (after switching the Webhook off), and raises a retryable error otherwise.
- Retry policy: initial interval 1 s, backoff ×2, max interval 1 h, schedule-to-close 24 h. When it runs out, the workflow marks the Delivery `failed`.
- Activities are async. Database work inside them runs in a worker thread through the existing synchronous `Database`. The API stays synchronous; this spec deliberately does not migrate it to async SQLAlchemy.
- Workflow code stays deterministic: no I/O, clock or randomness outside activities.

**Settings.** Add `TEMPORAL_ADDRESS` (unset = off), `TEMPORAL_NAMESPACE` (default `default`) and `TEMPORAL_TASK_QUEUE` (default `webhooks`). Document them in `deployment/.env.example`.

**Deployment.**
- Compose gets:
  - `temporal`: the Temporal server, with its own database in the existing Postgres instance.
  - `temporal-ui`: published on `127.0.0.1` only.
  - `worker` and `relay`: the app image with a different command.
- Local development runs `temporal server start-dev` (a `just temporal` recipe).
- `deploy.sh` brings the new services up with the rest.

**Observability.**
- Worker and relay expose `/metrics` on their own ports. Prometheus scrapes them:
  - `app_webhook_deliveries_total{outcome}`
  - `app_webhook_delivery_duration_seconds`
  - `app_event_relay_lag_seconds` (age of the oldest undispatched event)
- The Grafana "App (API)" dashboard gets a Webhooks row.
- A Prometheus alert rule fires when the relay lag is above 5 minutes for 5 minutes.
- Delivery logs use the `trace_id` filter like the rest. Temporal's OpenTelemetry interceptor propagates traces when OTel is enabled.

**Receiver example.** A short TypeScript (Node, no framework) receiver in `examples/webhook-receiver/` that verifies the signature, rejects stale timestamps and skips already-seen ids. It has a README showing how to point a Webhook at it in debug mode.

**ADR.** Record ADR 0002: domain events via a transactional outbox, with delivery orchestrated by Temporal rather than a queue such as Celery or RQ, and the reasons (durable retries, visibility, idempotent start by workflow id).

## Testing Decisions

- **Good tests** exercise behaviour from outside: what the API answers, what a receiver gets, and what a Delivery shows. They never assert on internal calls, workflow history structure or how many queries ran. Test each rule once, at the lowest layer that owns it.
- **Seam 1: the HTTP API through `ApiClient`** (`tests/harness.py` fixtures).
  - Add `webhooks` to the `RESOURCES` table in `test_conventions.py`: auth required, 404 for another user's or an unknown id, PATCH semantics, null refusal.
  - Router tests cover only what HTTP shows: the secret appears in the create response and nowhere else, the Deliveries list is paginated newest first, and the contract snapshot is updated with `--snapshot-update`.
  - A router test also checks that a PATCH changing a Task's status records exactly one `task.status_changed`, and that a PATCH not changing it records none. The check reads the event log through its repository; there is no public endpoint for events.
- **Seam 2: end to end through Temporal.**
  - Uses `temporalio.testing.WorkflowEnvironment.start_time_skipping()`, an in-process worker on the real workflow and activities, and the relay's dispatch step called once.
  - The receiver is a fake HTTP server built on `httpx.MockTransport`, injected through `wiring` (the HTTP client used by `send_delivery` is a wiring provider).
  - Scenarios:
    - a status change is delivered once with a valid signature that the test verifies independently;
    - a receiver failing twice then succeeding ends `delivered` with 3 attempts;
    - a receiver failing for over 24 hours of skipped time ends `failed`;
    - `410` switches the Webhook off after one attempt;
    - dispatching the same event twice starts one workflow and makes one Delivery per Webhook;
    - an inactive Webhook gets nothing;
    - another user's Webhook gets nothing.
  - These tests are marked so that `just check` runs them. The time-skipping test server is downloaded by the SDK on first use, and CI caches it.
- **Lower layers:**
  - Repository tests for the event log's claim and mark queries, in `tests/infra/repo/` like the existing ones.
  - Handler tests for the URL rule (https, private ranges, debug relaxation) and the signature function against a Standard Webhooks test vector.
- **Prior art:** `tests/entrypoints/http/test_conventions.py`, the router tests under `tests/entrypoints/http/routers/`, the idempotency middleware tests, and the `clock` seam for controlling time in handlers.
- `tests/test_migrations.py` covers the new tables automatically.

## Out of Scope

- Web and mobile UI for Webhooks and Deliveries. They are managed through the API, the generated client and the Temporal UI.
- MCP tools for Webhooks.
- Event types other than `task.status_changed`.
- Filtering a Webhook to chosen event types; every Webhook receives all of its user's events.
- Manually redelivering a failed Delivery, and rotating a Webhook's secret.
- Incoming webhooks, i.e. accepting events from other systems.
- Kafka, Redis Streams, Kedro, MongoDB read models, and an events API for reading the log.
- Retention or archiving of the event log.
- Migrating the API to async SQLAlchemy.
- OpenShift and Harbor deployment.

## Further Notes

- The user's motivation is interview preparation for a role built on Temporal, event-driven architecture, webhooks with request verification and idempotency, FastAPI, Postgres, Redis/Kafka, Prometheus/Grafana and Docker. Where a choice is otherwise even, prefer the more standard and explainable one (Standard Webhooks, transactional outbox, workflow id as dedup key).
- The existing `Idempotency-Key` middleware is the inbound mirror of this feature: there the server deduplicates the client's retries, here the receiver deduplicates the server's.
- Natural follow-ups, each its own spec: more event types (`time_entry.stopped`, `transaction.created`), a Kafka topic fed by the same relay, a Kedro pipeline over the event log, and a Webhooks section on the Konto page.
