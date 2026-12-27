# 05 — Deployment: Temporal, worker and relay in Compose

Status: ready-for-agent
Blocked by: 04

Spec: `../spec.md` (Deployment)

## What to build

Compose services `temporal` (own database in the existing Postgres), `temporal-ui` (published on
127.0.0.1 only), `worker` and `relay` (the app image, other command); `.env.example`; `deploy.sh`
and the local stack bring them up. Update AGENTS.md (services, commands).

## Acceptance

`just local-up` runs the whole pipeline: a status change in the web app reaches the example
receiver (07) or a request bin, and shows in the Temporal UI.

**2026-12-27**: The relay is gone (ADR 0004). `UpdateTask` starts `DeliverEvent` itself through the `EventPublisher` port before its commit, and the workflow's `load_event` waits for the commit or ends quietly after a rollback. Drop the relay service, its `/metrics` and the relay lag metric and alert from this issue; the spec's relay section is superseded too.
