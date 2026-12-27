#!/usr/bin/env bash
# Local Postgres servers (pgvector, the image production runs), in Docker.
#
#   scripts/pg.sh dev   the development database (just backend, migrate, seed,
#                       proto): 127.0.0.1:5433, data kept in the
#                       djangopersonal-dev-db volume. Settings' defaults point here.
#   scripts/pg.sh test  the test server (pytest): 127.0.0.1:5434, data in tmpfs
#                       and durability off, so it is fast and gone on restart.
#                       Each pytest worker creates its own database in it.
#
# Starts the container if needed and waits until it accepts connections.
set -euo pipefail

image=pgvector/pgvector:pg17-trixie

case "${1:-}" in
dev)
    name=djangopersonal-dev-db
    run=(-p 127.0.0.1:5433:5432 -v djangopersonal-dev-db:/var/lib/postgresql/data
        -e POSTGRES_DB=djangopersonal_db -e POSTGRES_USER=app_user -e POSTGRES_PASSWORD=supersecret
        "$image")
    user=app_user
    ;;
test)
    name=djangopersonal-test-db
    run=(-p 127.0.0.1:5434:5432 --tmpfs /var/lib/postgresql/data
        -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres
        "$image" -c fsync=off -c synchronous_commit=off -c full_page_writes=off
        -c max_connections=300)
    user=postgres
    ;;
*)
    echo "usage: $0 dev|test" >&2
    exit 2
    ;;
esac

if [ -z "$(docker ps -q --filter "name=^${name}$")" ]; then
    if [ -n "$(docker ps -aq --filter "name=^${name}$")" ]; then
        docker start "$name" >/dev/null
    else
        docker run -d --name "$name" --restart unless-stopped "${run[@]}" >/dev/null
    fi
fi

for _ in $(seq 1 60); do
    # Over TCP: during its first-start init the image runs a server on the
    # socket only, then restarts it.
    if docker exec "$name" psql -h 127.0.0.1 -U "$user" -d postgres -tAc "SELECT 1" >/dev/null 2>&1; then
        exit 0
    fi
    sleep 0.5
done
echo "$name did not start; see: docker logs $name" >&2
exit 1
