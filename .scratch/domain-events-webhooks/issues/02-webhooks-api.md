# 02 — Webhooks CRUD API

Status: ready-for-agent
Blocked by: —

Spec: `../spec.md` (Webhooks)

## What to build

`core/webhooks/` (create, list, retrieve, partial update, delete), table `webhooks`,
`/api/v1/webhooks/` with the operation ids from the spec. The secret is generated as
`whsec_<base64>` and returned only by create. URL rule in the handler: https only, host must not
resolve to loopback/private/link-local/reserved; both relaxed under `DEBUG`. Regenerate the API
client.

## Acceptance

- `webhooks` added to `RESOURCES` in `test_conventions.py`.
- Handler tests for the URL rule (https, each private range, DEBUG relaxation).
- Router test: secret in the create response, absent from retrieve and list.
- Contract snapshot updated; `just check` green.

## What you learn

SSRF and why a user-supplied URL is validated at registration *and* again at send time.
