# The commit the Docker images report on the Grafana "App (API)" dashboard;
# "-dirty" marks a build with uncommitted changes.
export APP_VERSION := `git describe --always --dirty 2>/dev/null || echo dev`

default:
    @just --list

install:
    npm install
    cd backend && uv sync

# Start the development Postgres (127.0.0.1:5433, data in the
# djangopersonal-dev-db volume); Settings' defaults point at it.
db:
    ./scripts/pg.sh dev

# Delete the development database with all its data (`just migrate` recreates the schema).
db-reset:
    docker rm -f djangopersonal-dev-db
    docker volume rm djangopersonal-dev-db

# Start the test Postgres (127.0.0.1:5434, in tmpfs); pytest also starts it on demand.
test-db:
    ./scripts/pg.sh test

# Run the API (FastAPI) on port 8000 with auto-reload. Every server recipe
# applies pending migrations first (starting the database), so it never lags the code.
backend: migrate
    cd backend && uv run uvicorn --factory personal.entrypoints.http.app:create_served_app --reload --port 8000

# Run the API on the LAN (0.0.0.0:8000) so a phone running the mobile app can
# reach it; this machine's LAN address is added to ALLOWED_HOSTS.
backend-lan: migrate
    cd backend && ALLOWED_HOSTS="localhost,127.0.0.1,$(ip -4 route get 1.1.1.1 | awk '{for (i = 1; i <= NF; i++) if ($i == "src") print $(i + 1)}')" uv run uvicorn --factory personal.entrypoints.http.app:create_served_app --reload --host 0.0.0.0 --port 8000

# Run the MCP server (streamable HTTP) on port 8001.
mcp: migrate
    cd backend && uv run python -m personal.entrypoints.mcp

# Run the admin panel (sqladmin) on port 8002; open http://localhost:8002/admin/.
admin: migrate
    cd backend && uv run uvicorn --factory personal.entrypoints.admin.app:create_served_app --reload --port 8002

# Run a throwaway Temporal dev server (gRPC on :7233, UI on http://localhost:8233).
temporal:
    docker run --rm --name djangopersonal-temporal -p 127.0.0.1:7233:7233 -p 127.0.0.1:8233:8233 temporalio/temporal:latest server start-dev --ip 0.0.0.0

# Run the Temporal worker that delivers Domain events (start `just temporal` first).
worker: migrate
    cd backend && TEMPORAL_ADDRESS="${TEMPORAL_ADDRESS:-localhost:7233}" uv run python -m personal.entrypoints.temporal

# Run the relay that hands recorded Domain events to Temporal.
relay: migrate
    cd backend && TEMPORAL_ADDRESS="${TEMPORAL_ADDRESS:-localhost:7233}" uv run python -m personal.entrypoints.relay

# Create a staff account for the admin panel, or promote an existing one.
createsuperuser username *flags:
    cd backend && uv run python -m personal.entrypoints.admin.create_superuser {{username}} {{flags}}

# Create an Alembic revision from model changes, e.g. `just makemigrations "add due dates"`.
makemigrations message: migrate
    cd backend && uv run alembic revision --autogenerate -m "{{message}}"

# Apply pending Alembic migrations to the database.
migrate: db
    cd backend && uv run alembic upgrade head

# Seed the dev database with demo data (refuses if the database is not empty).
seed: migrate
    cd backend && uv run python -m personal.entrypoints.seed_dev

# Generate the OpenAPI schema and the TypeScript API client (into packages/shared).
generate-api:
    cd backend && uv run python -c "import yaml; from personal.entrypoints.http.app import create_app; schema = create_app().openapi(); open('openapi.yaml', 'w').write(yaml.safe_dump(schema, allow_unicode=True, sort_keys=False))"
    cd frontend && npm run generate:api

# Regenerate the schema and TypeScript client and fail if either differs from
# the committed one (the API contract baseline). `git status` also catches new,
# untracked generated files, which `git diff` would miss.
check-api-client: generate-api
    #!/usr/bin/env bash
    set -euo pipefail
    changes=$(git status --porcelain --untracked-files=all -- backend/openapi.yaml packages/shared/src/generated/api)
    if [ -n "$changes" ]; then
        echo "Generated API client out of date; run 'just generate-api' and commit:" >&2
        echo "$changes" >&2
        exit 1
    fi

# Run the Vite development server.
frontend:
    cd frontend && npm run dev

# Run the Expo dev server for the mobile app (pair with `just backend-lan`).
mobile:
    cd mobile && npx expo start

# Install the APK; pass a serial from `adb devices` when several are attached.
mobile-install device="":
    adb {{ if device != "" { "-s " + quote(device) } else { "" } }} install -r ./mobile/djangopersonal.apk

# Print the bare host name from DOMAIN in .env (quotes, scheme and a trailing
# slash stripped); fails when it is missing.
_domain:
    #!/usr/bin/env bash
    set -euo pipefail
    domain=$(grep -E '^DOMAIN=' .env | tail -n1 | cut -d= -f2- | tr -d "\"' \r")
    domain=${domain#http://}; domain=${domain#https://}; domain=${domain%/}
    [ -n "$domain" ] || { echo "DOMAIN is not set in .env" >&2; exit 1; }
    echo "$domain"

# The [[DOMAIN]] placeholder in mobile/eas.json is filled only for the build.
# Build an Android APK in the EAS cloud against https://$DOMAIN (from .env).
mobile-apk:
    #!/usr/bin/env bash
    set -euo pipefail
    domain=$(just _domain)
    eas="$PWD/mobile/eas.json"
    cp "$eas" "$eas.bak"
    trap 'mv "$eas.bak" "$eas"' EXIT
    sed -i "s|\[\[DOMAIN\]\]|$domain|g" "$eas"
    echo "Building APK against https://$domain"
    cd mobile && npx eas-cli build --platform android --profile apk

# Needs the Android SDK (ANDROID_HOME, default ~/Android/Sdk) and JDK 17
# (JAVA_HOME, default /usr/lib/jvm/java-17-openjdk when it exists).
# Output: mobile/djangopersonal.apk, signed with the template's debug key.
# Build the APK on this machine (no Expo account) against https://$DOMAIN.
mobile-apk-local:
    #!/usr/bin/env bash
    set -euo pipefail
    domain=$(just _domain)
    export ANDROID_HOME=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}
    [ -d "$ANDROID_HOME" ] || { echo "Android SDK not found at $ANDROID_HOME; set ANDROID_HOME" >&2; exit 1; }
    if [ -z "${JAVA_HOME:-}" ] && [ -d /usr/lib/jvm/java-17-openjdk ]; then
        export JAVA_HOME=/usr/lib/jvm/java-17-openjdk
    fi
    export EXPO_PUBLIC_API_URL="https://$domain"
    echo "Building APK locally against $EXPO_PUBLIC_API_URL"
    cd mobile
    npx expo prebuild --platform android --clean --no-install
    (cd android && ./gradlew assembleRelease)
    cp android/app/build/outputs/apk/release/app-release.apk djangopersonal.apk
    echo "APK: $PWD/djangopersonal.apk"

# --- Prototyping (isolated app copy + screenshots) ---------------------------

# Start an isolated web app (API :8010, Vite :5180, its own seeded database
# djangopersonal_proto on the development Postgres).
proto-up:
    ./scripts/proto.sh up

# Also start Metro for the Expo app (:8091) on the isolated API and forward
# both into the running Android emulators; open exp://127.0.0.1:8091 in Expo Go.
proto-mobile:
    ./scripts/proto.sh mobile

# Stop the isolated app (keeps its database).
proto-down:
    ./scripts/proto.sh down

# Show whether the isolated app is running.
proto-status:
    ./scripts/proto.sh status

# Stop the isolated app and delete its database, logs and screenshots.
proto-reset:
    ./scripts/proto.sh reset

# Screenshot pages of the isolated app, e.g. `just shot /tasks --viewport mobile`.
[positional-arguments]
shot *args:
    node frontend/scripts/screenshot.mjs "$@"

# Run Storybook (component workshop) on port 6006.
storybook:
    cd frontend && npm run storybook

# Format the frontend and mobile sources with Prettier.
format:
    npx prettier --write frontend/src frontend/tests frontend/scripts frontend/vite.config.ts mobile/app mobile/src mobile/tests

# Fail if any frontend or mobile source is not Prettier-formatted.
format-check:
    npx prettier --check frontend/src frontend/tests frontend/scripts frontend/vite.config.ts mobile/app mobile/src mobile/tests

# Type-check the backend with mypy (strict).
typecheck:
    cd backend && uv run mypy .

# Lint the backend with ruff (unused/duplicate imports, import order); `just lint-backend --fix` repairs.
lint-backend *args:
    cd backend && uv run ruff check . {{args}}

# Format the backend with ruff (format-backend-check: verify only).
format-backend:
    cd backend && uv run ruff format .

format-backend-check:
    cd backend && uv run ruff format --check .

# Type-check, lint and test the backend, then validate the frontend.
check:
    just typecheck
    just lint-backend
    just format-backend-check
    cd backend && uv run pytest
    cd frontend && npm test
    cd frontend && npm run lint
    cd frontend && npm run build
    cd mobile && npm test
    npm run typecheck --workspace @personal/shared --workspace mobile
    npx oxlint --config frontend/.oxlintrc.json packages/shared/src mobile/app mobile/src mobile/tests

# --- Deployment -------------------------------------------------------------

compose := "docker compose -f deployment/docker-compose.yml"

# Build the deployment Docker images.
deploy-build:
    {{compose}} build

# Start the deployment stack in the background.
deploy-up:
    ./deployment/config_hashes.sh {{compose}} up --detach

# Stop and remove the deployment stack.
deploy-down:
    {{compose}} down

# Restart the app and frontend containers.
deploy-restart:
    {{compose}} restart app frontend

# Follow logs from the deployment stack (optionally for one service).
deploy-logs service="":
    {{compose}} logs --follow {{service}}

# Create or promote an admin-panel staff account inside the app container.
deploy-createsuperuser username:
    {{compose}} run --rm app python -m personal.entrypoints.admin.create_superuser {{username}}

# Apply the Alembic migrations inside the app container.
deploy-migrate:
    {{compose}} run --rm app alembic upgrade head
    {{compose}} restart app

# Back up the database now (the daily kind: local rotation + offsite copy).
deploy-backup:
    {{compose}} run --rm backup backup.sh daily

# List the database dumps on the VPS and the offsite snapshots.
deploy-backups:
    {{compose}} run --rm backup sh -c 'ls -lh /backups/*/; [ -z "$RESTIC_REPOSITORY" ] || restic snapshots'

# Replace the database with a dump: latest, <dir>/<file>.dump or offsite[:<id>].
# Stops app, mcp and admin for the restore; dumps the current database first.
deploy-restore source:
    {{compose}} stop app mcp admin
    {{compose}} run --rm backup restore.sh {{source}} --yes
    ./deployment/config_hashes.sh {{compose}} up --detach app mcp admin

# Run the full VPS deploy flow (build, migrate, nginx, up).
deploy:
    ./deployment/deploy.sh

# --- Local stack (app + frontend + db + monitoring + local nginx) ------------

compose-local := compose + " -f deployment/docker-compose.local.yml"

# Build images and start the whole stack locally, reverse proxy on :80.
# Restarts nginx afterwards: `up --build` recreates app/frontend, which can
# change their IPs, and the long-lived nginx container would otherwise keep
# the stale upstream IPs and answer 502 until restarted.
local-up:
    ./deployment/config_hashes.sh {{compose-local}} up --detach --build
    {{compose-local}} restart nginx

# Stop the local stack (keeps named volumes).
local-down:
    {{compose-local}} down

# Show local stack container status.
local-status:
    {{compose-local}} ps

# Follow local stack logs (optionally for one service).
local-logs service="":
    {{compose-local}} logs --follow {{service}}

# Apply the Alembic migrations against the local stack.
local-migrate:
    {{compose-local}} run --rm app alembic upgrade head
    # The app reports the schema revision at startup (Grafana "Database migrations").
    {{compose-local}} restart app

# Create or promote a staff account for the local stack's admin panel.
local-createsuperuser username:
    {{compose-local}} run --rm app python -m personal.entrypoints.admin.create_superuser {{username}}

# Seed the local stack's database with demo data (refuses if it is not empty).
# The image has no dev dependencies, so the throwaway container installs factory-boy first.
local-seed: migrate
    {{compose-local}} run --rm app sh -c "uv pip install --quiet factory-boy==3.3.3 && python -m personal.entrypoints.seed_dev"

# Wipe the local stack including volumes (destroys the database).
local-reset:
    {{compose-local}} down --volumes

# --- Claude Code telemetry (local Alloy + Prometheus + Loki + Grafana) --------

compose-telemetry := "docker compose -f deployment/claude-telemetry/docker-compose.yml"

# Start the telemetry stack; Grafana on http://localhost:3003, OTLP on :14317.
telemetry-up:
    {{compose-telemetry}} up --detach

# Stop the telemetry stack (keeps collected data).
telemetry-down:
    {{compose-telemetry}} down

# Follow telemetry stack logs (optionally for one service).
telemetry-logs service="":
    {{compose-telemetry}} logs --follow {{service}}
