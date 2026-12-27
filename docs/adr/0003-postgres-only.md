# 0003: Postgres everywhere, no SQLite

Status: accepted, 2026-12-27.

## Context

Production has always run on Postgres (with pgvector), while local development and the whole test suite ran on SQLite, so that neither needed a database server. Keeping both cost more than it saved:

- **Code paths per database.** Partial indexes and JSON columns needed a `sqlite_where` or a JSON variant next to the Postgres form. Upserts chose `sqlite.insert` or `postgresql.insert`, and the note-chunk search ranked in numpy instead of pgvector. Tests covered the SQLite path, while production ran the other one, which only a few opt-in tests reached.
- **Concurrency workarounds.** SQLite allows one writer, so every transaction started with `BEGIN IMMEDIATE` (WAL, a busy timeout), and tests had to end their transactions before a request could write.
- **What the outbox needed.** The event relay (ADR 0002, since replaced by ADR 0004) relied on row locks and `FOR UPDATE SKIP LOCKED`, which SQLite does not have.
- **Different behaviour.** Booleans, time zones, collations and UUIDs behave differently on SQLite, so a test passing on SQLite said less about production.

## Decision

The backend runs only on Postgres 17 with pgvector (`pgvector/pgvector:pg17-trixie`), the image production uses.

- **Development**: `just db` (`scripts/pg.sh dev`) runs it in Docker on 127.0.0.1:5433 with a named volume. `Settings`' `POSTGRES_*` defaults point there. Every recipe that touches the database starts it through `just migrate`.
- **Prototyping**: `just proto-up` uses its own database, `djangopersonal_proto`, on the same server.
- **Tests**: run on `scripts/pg.sh test` (127.0.0.1:5434, data in tmpfs, durability off). pytest starts it when it is not running. Each xdist worker creates its own database with the models' schema, and the tables are truncated after each test. CI runs the same image as a service container, selected with `TEST_POSTGRES_URL`.
- **Code**: every dialect branch is removed from the code. Old migrations keep their `sqlite_where` and dialect checks: they are history and harmless on Postgres.

## Consequences

- Development and tests need Docker. The suite still runs in about 20 s.
- Tests see production's behaviour: real booleans and UUIDs, `timestamptz`, pgvector, and row locks.
- An existing `backend/db.sqlite3` is no longer read. Its data is not migrated: development data is seeded (`just seed`).
