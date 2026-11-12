# B-041 VLC observation adapter

Date: 2026-10-29. Implemented and verified locally; automated results below. The user must still verify automatic collection through the rebuilt desktop app. No password was requested/read from chat or VLC configuration, and tests use isolated roots and synthetic credentials/media identities.

## User-run B-040 evidence

The user supplied sanitized probe summaries for VLC 3.0.23 Vetinari/API 3: stopped, playing, paused. Playing/paused report available position/duration/current local URI. Stopped reports available numeric time but no duration/current URI; this motivated preserving prior progress instead of storing VLC's reset-to-zero as a final offset. The executable was found under Program Files (x86); the setup guide now uses the verified path. No real raw response, filename, path or password is copied into fixtures. Time units are additionally checked against pinned VideoLAN source; live EOF/control/seek accuracy are not claimed.

## Files and behavior

- `connectors/vlc/listener.py`: native Windows loopback/owner guard.
- `connectors/vlc/transport.py`: bounded private read transport, provider validation and opaque local-file identity.
- `connectors/vlc/normalizer.py`: sequenced snapshot/play/pause/heartbeat/seek/stop/disconnect normalization and conservative epoch boundaries.
- `connectors/vlc/worker.py`: explicit enable/disable, bounded unchanged-event retry, backoff and sanitized health.
- `api/connections.py`, API scope rules and core composition: session-password commands, status, startup disabled state and shutdown ownership.
- Repository/UoW ports: stable endpoint/device registration, persisted disable state and sanitized driver errors. Alembic 0001 remains unchanged.
- React Connections screen/client/tests: password cleared on submit, no persistence, status/error/freshness/disable controls.
- Synthetic transport/normalizer/worker/API/Windows tests, real loopback HTTP-to-SQLite test, browser connection-boundary extension and frozen dependency/owner rejection check.
- httpx 0.28.1 promoted into runtime requirements with updated uv lock; no version changes.

See [ADR-012](../decisions/ADR-012-opt-in-vlc-observation.md) for exact limits, identity and completion decisions. Internal tests prove durable progress and conservative evidence; they do not prove this user's VLC automatically tracks yet. Stop does not imply completion, and resume/control/saved credentials remain B-042.

## Verification

Environment: existing Windows x64/Python 3.14.2, SQLite 3.50.4, Rust 1.99.1, Node 22.22.2/npm 10.9.7; runtime httpx remains pinned at 0.28.1. No schema revision or other dependency version changed.

| Check | Result |
|---|---|
| `python -m pytest backend/tests -q` | PASS: **359 tests** including 32 new VLC boundary/normalizer/worker/API/Windows cases and one new real HTTP-to-SQLite/reopen integration. No skipped tests. |
| `python -m ruff check backend` / `format --check backend` | PASS; 59 Python files formatted. |
| Frontend `npm test` | PASS: **31 tests**, including six Connections cases for opt-in, password clearing, error privacy, disable and status-poll cleanup. |
| TypeScript/Vite build | PASS, including E2E sources. |
| Playwright browser flow | PASS: **one expanded scenario** using real API/auth/CORS/SQLite/restart/catalog, plus Connections enable and wrong-owner rejection. Native IPC is substituted; the non-VLC listener receives zero credential-bearing TCP connections and the field is empty afterward. |
| Rust tests / fmt / Clippy | PASS: **nine lifecycle tests**, rustfmt and locked all-target Clippy with warnings denied. Zero-test harnesses not counted. |
| Locked native release and portable staging | PASS: latest UI/backend staged together. Frozen tests instantiate httpx, check actual Win32 listener ownership and reject a synthetic non-VLC listener; status/response/stderr contain no test password. |
| Backend lock / artifacts / whitespace | PASS: lock resolves 52 packages with the reviewed runtime-group promotion; 205 artifact checks including 160 local link targets; whitespace/exclusions across 158 text sources and `git diff --check` pass. Six unchanged Mermaid sources checked for inventory, not syntax. No test app/sidecar/fixture processes remain. |

Native Windows socket ownership queries and a real HTTP fake-player-to-worker-to-file-backed SQLite/reopen scenario are exercised. The actual provider and positive owner identity are synthetic in that HTTP integration; actual wrong-owner detection is separately tested against real sockets. The frozen case verifies dependency closure and denial before sending credentials. No user VLC process/password is used by tests. Duplicate retries retain one event/ordinal, storage driver errors are translated without leaking SQL to the worker, and stop's reset position does not erase saved progress.

The prior computer-use helper failure leaves rendered native IPC/CSP and normal window-close verification open. Current process-level tests prove narrower ownership/cleanup behavior. No clean-VM, live collector/EOF/resume/control, large-history performance or remote CI success is claimed. Changes remain uncommitted and unpushed.

## User validation and remaining scope

Open the rebuilt portable MediaMark, choose Connections, enter the local VLC HTTP password and Connect VLC. Play/pause/seek a local file and confirm Home reflects the saved offset. Disconnect and confirm polling stops; restart MediaMark and confirm progress remains while VLC stays disabled until explicitly reconnected. See [step-by-step guide](../development/VLC_CONNECTION.md).

Still open: actual desktop/VLC collector and seek/disconnect end-to-end evidence, automatic EOF/completion inference, Windows credential persistence/open/resume (B-042), performance, native visual/normal-close/clean-VM and remote CI. No commit or push is performed by this task.
