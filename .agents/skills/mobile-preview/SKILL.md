---
name: mobile-preview
description: Run DjangoPersonal's mobile app (Expo) on an Android emulator against an isolated, seeded backend, and screenshot or drive its screens. Use when asked to run, open, look at, test or screenshot the mobile app, to prototype a mobile UI, or to check a mobile change on a real screen rather than with tsc.
---

# Mobile preview

The Expo app runs in Expo Go on an Android emulator, against the same isolated backend as `app-preview`: API on :8010 with its own seeded database (`djangopersonal_proto` on the development Postgres), plus Metro on :8091. It never touches the user's own `just backend` / `just mobile` or their phone. Metro reloads on code changes, so edit the code and look again; there is no need to restart.

## 1. Boot the emulator

The AVD is `Medium_Phone_API_37.0` (Expo Go is installed on it).

- **In T3 Code:** call `device_list`, then `device_open` with `hostId: local`, `deviceId: Medium_Phone_API_37.0`. The first boot can outlast the tool's wait and report "failed to boot" while the emulator keeps starting. Call `device_open` again after a minute. It returns the `agent-device` command bound to the emulator; use it for every tap, text entry and screenshot, as T3's device rules require.
- **Elsewhere:** `~/Android/Sdk/emulator/emulator -avd Medium_Phone_API_37.0 -no-window -no-audio &`. Wait until `adb -e shell getprop sys.boot_completed` prints `1`.

Never use the user's physical phone (the `OnePlus` devices) unless they ask.

## 2. Start the servers

```bash
just proto-mobile   # proto API + Metro :8091, adb reverse into every running emulator
just proto-status
just proto-down     # stops Metro too
```

Run `just proto-mobile` after the emulator is up, because it forwards the ports only into emulators that are already running. If it is run earlier, run it again; it is idempotent. Logs are in `.proto/metro.log` and `.proto/backend.log`.

## 3. Open the app

```bash
agent-device open host.exp.exponent exp://127.0.0.1:8091
agent-device open host.exp.exponent "exp://127.0.0.1:8091/--/counters/<id>"   # any route
```

Routes are the files in `mobile/app/`; Expo Router groups such as `(tabs)` and `(modals)` are not part of the path (`/counters`, `/time`, `/expenses`, `/task?taskId=…`). Get ids from the proto API:

```bash
tok=$(curl -s -X POST http://127.0.0.1:8010/api/v1/auth/login/ -H 'Content-Type: application/json' \
  -d '{"username":"demo","password":"devpass123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access"])')
curl -s http://127.0.0.1:8010/api/v1/counters/ -H "Authorization: Bearer $tok"
```

Things that come up on the first run:

1. Bundling takes about a minute.
2. Expo's developer menu opens: press **Continue**, then **Close**.
3. The app shows the sign-in page. Sign in as `demo` / `devpass123`. `fill` works on the user name, but not on the password field: `press` the password field, then `type devpass123`.
4. Android asks about notifications; answer with `alert accept`.

The session survives later `open` calls.

## Drive and look

- `agent-device snapshot -i` lists the controls with `@eN` refs. Calendar days have no button role; use `snapshot --force-full` to see them (`"3 grudnia: brak wpisów"`).
- Any action expires the refs, so take a new snapshot before the next one.
- Long press: `agent-device longpress @e68 700` (the hold time in ms is positional).
- Look with `device_screenshot` (T3) or `agent-device screenshot /abs/path.png`.
- The grey gear floating in the top-right corner is Expo Go's own tools button, not part of the app.

## Notes

- Metro reloads edits to existing files but does not notice a **new** file: a new module fails as `Unable to resolve module` and the app keeps the old bundle. Restart Metro: `kill -- -$(cat .proto/metro.pid); rm .proto/metro.pid; just proto-mobile`, then reopen the app with `open … --relaunch`.

- To change the API code, edit it: the proto backend reloads. After a model change, run `just proto-mobile` again, which migrates first.
- Data you create stays in the `djangopersonal_proto` database. `just proto-reset` gives a fresh seed.
- `EXPO_PUBLIC_API_URL` is baked into the bundle (`http://127.0.0.1:8010`). Inside the emulator, 127.0.0.1 reaches this machine only through `adb reverse`. If requests fail after an emulator restart, run `just proto-mobile` again.
- For the web app, use `app-preview`.
