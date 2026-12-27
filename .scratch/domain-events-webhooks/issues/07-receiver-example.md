# 07 — Example receiver in TypeScript

Status: ready-for-agent
Blocked by: 03

Spec: `../spec.md` (Receiver example)

## What to build

`examples/webhook-receiver/`: Node, no framework. Verifies the signature, rejects timestamps
older than 5 minutes, skips already-seen event ids. README: run it, register a Webhook at it with
the backend in DEBUG, change a Task's status.

## Acceptance

A delivery from the local backend is accepted; a tampered body, a stale timestamp and a repeated
id are each rejected or skipped.
