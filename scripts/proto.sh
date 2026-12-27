#!/usr/bin/env bash
# An isolated copy of the app for prototyping and screenshots.
#
# It runs beside the usual `just backend` / `just frontend` / `just mobile`
# without touching them: its own ports (API :8010, Vite :5180, Metro :8091)
# and its own database, djangopersonal_proto on the development Postgres
# (scripts/pg.sh dev), seeded with the demo data on first start. The servers
# reload on code changes. Logs: .proto/<name>.log.
#
# `mobile` adds Metro for the Expo app, pointed at the isolated API, and
# forwards both ports into the running Android emulators (adb reverse), so
# Expo Go there opens exp://127.0.0.1:8091.
#
#   scripts/proto.sh up | mobile | down | status | reset | logs
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
dir="$root/.proto"
api_port=${PROTO_API_PORT:-8010}
web_port=${PROTO_WEB_PORT:-5180}
metro_port=${PROTO_METRO_PORT:-8091}
adb=$(command -v adb || echo "${ANDROID_HOME:-$HOME/Android/Sdk}/platform-tools/adb")
# The shell may point at another Postgres; the prototype always uses its own
# database on the development server.
unset POSTGRES_HOST POSTGRES_PORT POSTGRES_USER POSTGRES_PASSWORD REDIS_URL OTEL_EXPORTER_OTLP_ENDPOINT
export POSTGRES_DB=djangopersonal_proto

running() { [ -f "$dir/$1.pid" ] && kill -0 "$(cat "$dir/$1.pid")" 2>/dev/null; }

start() { # name, command...
    local name=$1; shift
    if running "$name"; then
        echo "$name already running (pid $(cat "$dir/$name.pid"))"
        return
    fi
    # setsid: own process group, so `down` also stops reloader and npm children.
    setsid "$@" >"$dir/$name.log" 2>&1 </dev/null &
    echo $! >"$dir/$name.pid"
}

stop() { # name
    local name=$1
    if running "$name"; then
        kill -- -"$(cat "$dir/$name.pid")" 2>/dev/null || true
        echo "stopped $name"
    fi
    rm -f "$dir/$name.pid"
}

wait_for() { # name, url[, expected body]
    for _ in $(seq 1 60); do
        if [ -n "${3:-}" ]; then
            if [ "$(curl -fs "$2" 2>/dev/null)" = "$3" ]; then return; fi
        elif curl -fs -o /dev/null "$2"; then return; fi
        if ! running "$1"; then
            echo "$1 exited; last log lines:" >&2
            tail -n 30 "$dir/$1.log" >&2
            exit 1
        fi
        sleep 1
    done
    echo "$1 did not answer at $2 within 60 s; see $dir/$1.log" >&2
    exit 1
}

up() {
    mkdir -p "$dir"
    "$root/scripts/pg.sh" dev
    if [ -z "$(docker exec djangopersonal-dev-db psql -U app_user -d postgres -tAc \
        "SELECT 1 FROM pg_database WHERE datname = '$POSTGRES_DB'")" ]; then
        docker exec djangopersonal-dev-db createdb -U app_user "$POSTGRES_DB"
        rm -f "$dir/seeded"
    fi
    cd "$root/backend"
    uv run --quiet alembic upgrade head
    if [ ! -f "$dir/seeded" ]; then
        uv run --quiet python -m personal.entrypoints.seed_dev --seed 1 >/dev/null
        touch "$dir/seeded"
    fi
    start backend uv run uvicorn --factory personal.entrypoints.http.app:create_served_app \
        --reload --host 127.0.0.1 --port "$api_port"
    cd "$root/frontend"
    start frontend env VITE_PROXY_TARGET="http://127.0.0.1:$api_port" npx vite --host 127.0.0.1 --port "$web_port" --strictPort
    wait_for backend "http://127.0.0.1:$api_port/health"
    wait_for frontend "http://127.0.0.1:$web_port/"
    echo "Prototype app: http://127.0.0.1:$web_port  (log in as demo / devpass123)"
}

# The Android devices to forward the ports into: $ANDROID_SERIAL, or every
# running emulator.
emulators() {
    if [ -n "${ANDROID_SERIAL:-}" ]; then echo "$ANDROID_SERIAL"; return; fi
    "$adb" devices | awk '$1 ~ /^emulator-/ && $2 == "device" { print $1 }'
}

mobile() {
    up
    cd "$root/mobile"
    # EXPO_PUBLIC_* is inlined into the bundle; 127.0.0.1 inside the
    # emulator reaches this machine through adb reverse.
    start metro env EXPO_PUBLIC_API_URL="http://127.0.0.1:$api_port" CI=1 \
        npx expo start --port "$metro_port"
    wait_for metro "http://127.0.0.1:$metro_port/status" "packager-status:running"
    if [ ! -x "$adb" ]; then
        echo "adb not found; forward ports $metro_port and $api_port yourself" >&2
    else
        local forwarded=0
        for serial in $(emulators); do
            "$adb" -s "$serial" reverse "tcp:$metro_port" "tcp:$metro_port" >/dev/null
            "$adb" -s "$serial" reverse "tcp:$api_port" "tcp:$api_port" >/dev/null
            echo "forwarded :$metro_port and :$api_port into $serial"
            forwarded=1
        done
        [ "$forwarded" = 1 ] || echo "no running emulator; start one and run this again" >&2
    fi
    echo "Prototype mobile app: exp://127.0.0.1:$metro_port  (log in as demo / devpass123)"
}

status() {
    for name in backend frontend metro; do
        if running "$name"; then echo "$name: running (pid $(cat "$dir/$name.pid"))"
        else echo "$name: stopped"; fi
    done
    echo "web: http://127.0.0.1:$web_port  api: http://127.0.0.1:$api_port  mobile: exp://127.0.0.1:$metro_port"
}

case "${1:-}" in
    up) up ;;
    mobile) mobile ;;
    down) stop metro; stop frontend; stop backend ;;
    status) status ;;
    reset)
        stop metro; stop frontend; stop backend
        if docker ps -q --filter name=^djangopersonal-dev-db$ | grep -q .; then
            docker exec djangopersonal-dev-db dropdb -U app_user --if-exists --force "$POSTGRES_DB"
        fi
        rm -rf "$dir"; echo "removed $dir and the $POSTGRES_DB database" ;;
    logs) tail -n 50 -f "$dir"/*.log ;;
    *) echo "usage: $0 up|mobile|down|status|reset|logs" >&2; exit 1 ;;
esac
