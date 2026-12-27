# 04 — Temporal workflow, worker and relay

Status: ready-for-agent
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
