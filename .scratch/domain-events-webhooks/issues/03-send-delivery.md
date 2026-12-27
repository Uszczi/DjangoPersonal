# 03 — Signing and sending one Delivery (no Temporal yet)

Status: ready-for-agent
Blocked by: 01, 02

Spec: `../spec.md` (Wire format, `send_delivery`, Deliveries list)

## What to build

Table `webhook_deliveries` (unique on event + webhook). A plain, Temporal-free use case that plans
Deliveries for an event (one `pending` row per active Webhook of the event's user) and another
that sends one: re-resolves the URL, signs with Standard Webhooks headers, POSTs with a 10 s
timeout through an `httpx` client supplied by `wiring`, records the attempt in its own
transaction, and reports the outcome as delivered / retry / gone (410 switches the Webhook off).
`GET /api/v1/webhooks/{id}/deliveries/` (paginated, newest first).

## Acceptance

- Signature matches a Standard Webhooks test vector.
- With `httpx.MockTransport`: 2xx → delivered; 500/timeout → retryable, attempt recorded;
  410 → failed and Webhook inactive.
- Planning twice makes no duplicate Delivery; inactive / other user's Webhooks get none.
- `just check` green.

## What you learn

Standard Webhooks (HMAC over `id.timestamp.body`, replay window), at-least-once delivery and why
the receiver deduplicates by event id.
