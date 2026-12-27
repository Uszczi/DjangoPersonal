# 06 — Webhook metrics, dashboard and alert

Status: ready-for-agent
Blocked by: 04, 05

Spec: `../spec.md` (Observability)

## What to build

`/metrics` on the worker and relay with `app_webhook_deliveries_total{outcome}`,
`app_webhook_delivery_duration_seconds`, `app_event_relay_lag_seconds`; Prometheus scrape config;
a Webhooks row on the "App (API)" Grafana dashboard; an alert for relay lag > 5 min for 5 min;
delivery log lines with event id, webhook id, status and `trace_id`; Temporal's OTel interceptor.

## Acceptance

Stopping the relay on the local stack makes the lag panel climb and the alert fire.

**2026-12-27**: The relay is gone (ADR 0004). `UpdateTask` starts `DeliverEvent` itself through the `EventPublisher` port before its commit, and the workflow's `load_event` waits for the commit or ends quietly after a rollback. Drop the relay service, its `/metrics` and the relay lag metric and alert from this issue; the spec's relay section is superseded too.
