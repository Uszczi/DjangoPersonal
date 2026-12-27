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
