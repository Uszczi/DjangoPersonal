# 04 — Temporal workflow, worker and relay

Status: in-review
Blocked by: 03

Spec: `../spec.md` (Relay, Temporal workflow and worker, Settings, Testing seam 2)

## What to build

`TEMPORAL_*` settings. `entrypoints/temporal/`: workflow `DeliverEvent(event_id)` with activities
`plan_deliveries` and `send_delivery` wrapping the use cases from 03, the retry policy (1 s, ×2,
max 1 h, 24 h schedule-to-close), marking `failed` when it runs out; the worker (`just worker`).
`entrypoints/relay`: polls undispatched events, starts `event-<id>` with a duplicate-rejecting
reuse policy, marks dispatched (`just relay`); refuses to start without `TEMPORAL_ADDRESS`.
`just temporal` runs `temporal server start-dev`.

## Acceptance

The end-to-end scenarios from the spec's Testing seam 2, on
`WorkflowEnvironment.start_time_skipping()`, run by `just check` and CI.

## What you learn

Durable execution: deterministic workflow code vs activities, retries that survive a restart,
workflow id as the deduplication key, and what happens when the relay crashes between start and
mark.

## Comments

**2026-12-27**: Started before 02 and 03, to learn Temporal first. This part is done:
- the `TEMPORAL_*` settings;
- the worker (`just worker`) and the relay (`just relay`), each refusing to start without an address;
- `just temporal` (the `temporalio/temporal` image, since the CLI isn't installed);
- workflow `DeliverEvent` with the retry policy;
- tests on the time-skipping server: retries, a day of failures, a non-retryable failure, crash between start and mark.

The workflow runs a single stand-in activity, `announce_event`, which loads the envelope and logs it. Once 02 and 03 are done, the following remain:
- replace it with `plan_deliveries` and `send_delivery`;
- mark a Delivery `failed` when its retries run out;
- the spec's end-to-end Webhook scenarios.

**2026-12-27**: The relay is gone (ADR 0004). `UpdateTask` starts `DeliverEvent` itself through the `EventPublisher` port before its commit, and the workflow's `load_event` waits for the commit or ends quietly after a rollback. Drop the relay service, its `/metrics` and the relay lag metric and alert from this issue; the spec's relay section is superseded too.
