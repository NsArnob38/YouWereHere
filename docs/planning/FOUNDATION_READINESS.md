# Local foundation readiness

Date: 2026-10-28. Local foundation verified for the first user-configured VLC read probe. No player is enabled or monitored automatically; real VLC tracking/resume is not implemented yet.

Superseded in part on 2026-10-29: the user supplied basic VLC state probes and B-041 now implements an explicitly enabled observation adapter/Connections screen. Historical counts and probe-only status below describe the foundation snapshot. Current implementation/results and still-open live desktop/resume gates are in the [B-041 report](B041_VLC_ADAPTER_REPORT.md).

## Delivered in this continuation

- B-015: strict scoped HTTP intake, atomic append/session/progress projections, provisional source/playable records, idempotency/conflicts and paginated authenticated queries. Existing Alembic 0001 is unchanged.
- B-016: explicit marked-root simulation CLI and startup recovery boundaries. Synthetic eight-event sequence saves 754000 ms with 4000 ms active time; repeat does not duplicate events. Actual subprocess exit retains committed playback and startup marks the open session interrupted.
- B-017: React saved-progress/recent-session dashboard with real HTTP queries, labels, pagination, polling, retry and truthful data states.
- B-018: pinned single-instance plugin and restricted owned-service restart; current native build, duplicate-launch suppression and abrupt-owner cleanup pass. Rendered native/window-close and clean-VM gates remain open.
- B-019: Windows workflow definition added for locked installs, lint/tests, browser rehearsal and native builds. Remote CI has not run; no push is authorized.

- B-020: offline title/playable create/edit/list/search and expected-revision source confirmation. Both progress groups rebuild atomically; old provisional records and immutable events remain preserved.
- B-030: explicit maintenance replay and evidence tests covering shuffled arrivals, gaps, late terminal suffixes, skew, seek/rate/null behavior, recovery and completion history. No large-history performance claim.
- B-040 preparation: installed VLC 3.0.23 identified without reading user configuration/history; pinned source reviewed. Developer-only read probe is ready, with 13 synthetic transport/listener/prompt tests. The live gate waits for user HTTP/password setup.

Architecture details: [ADR-010](../decisions/ADR-010-transactional-playback-foundation.md), [ADR-011](../decisions/ADR-011-manual-catalog-and-vlc-probe-gate.md) and [current pipeline](../architecture/PLAYBACK_PIPELINE.md). Clean-VM, rendered native UI/CSP, normal close, real VLC and Spotify support are not implied by source/browser tests.

## Validation results

Environment remains Windows x64, Python 3.14.2/SQLite 3.50.4, locked FastAPI/Pydantic/SQLAlchemy/Alembic, Rust 1.99.1 and Node 22.22.2/npm 10.9.7. Backend lock is unchanged. Native lock adds `tauri-plugin-single-instance` 2.5.5 and its dependency closure; frontend lock adds development-only Playwright 1.64.1 and its pinned browser tooling.

| Check | Result |
|---|---|
| Full backend `python -m pytest backend/tests -q` | PASS: **326 tests**, no skips. Includes real-file concurrent duplicate/conflict/rollback/commit failure, recovery/replay/rematch, and rebuilt source/frozen/native integration. |
| `python -m ruff check backend` / `format --check backend` | PASS; 51 Python files formatted. |
| Frontend `npm test` | PASS: **25 tests** covering readiness/client, dashboard, catalog/edit/confirmation and restart UI. These mock IPC/fetch. |
| TypeScript/Vite build | PASS, including type checking of UI, Playwright configuration and E2E sources. |
| `npm run test:e2e` | PASS: **one Chromium scenario**, real authenticated loopback HTTP/SQLite across backend restart, then manual series/episode creation and source confirmation with unchanged 12:34 progress. Native IPC is substituted. Screenshot reviewed at ignored `runtime/evidence/dashboard-simulation.png`. |
| Rust `cargo test --locked --features test-fixtures` | PASS: **nine lifecycle tests**; zero-test harnesses not counted. |
| rustfmt / Clippy `--locked --all-targets --features test-fixtures -- -D warnings` | PASS. |
| Locked native release / portable staging | PASS with current backend/frontend. Frozen runtime reads actual synthetic 754000 ms progress and 4000 ms active time, serves catalog, and denies desktop event-write authority. |
| Native owner/duplicate-launch smoke | PASS: second launch exits without starting its own data root; first owner/child remain. Abrupt owner exit removes the child and database can reopen within the bounded cleanup deadline. System Python is absent from the test PATH. |
| Backend lock / source whitespace / artifacts | PASS: unchanged lock resolves 52 packages; 146 text sources checked, generated runtimes/private databases excluded; 184 artifact checks including 139 local link targets; `git diff --check` passes. Six unchanged Mermaid files checked for inventory, not syntax. No test app/sidecar/fixture processes remain. |

The native recovery test exposed a Windows exit/lease-release timing gap. It now checks actual lease availability for up to 5 seconds after observed process exit, retrying only `storage_in_use`; a persistent lease or other storage error still fails. No production ownership guard was weakened and no tests were removed. Type checking also caught unsupported RTL selector options, which were corrected before the final release build.

## Open gates and handoff

The computer-use skill's native helper failed with `failed to connect native pipe ... (os error 2)`. No native screenshot, real IPC/CSP rendering assertion or normal window-close interaction is claimed. Browser screenshot/restart evidence and native process evidence are separate. Clean Windows without installed Python, NSIS/signing, large-history performance, physical disk/power-loss and remote CI execution remain open. The workflow is prepared but has not been pushed/run; source changes remain uncommitted.

The next user-dependent gate is [VLC setup and read probe](../development/VLC_CONNECTION.md). A real response contract is required before B-041 polling/normalization and B-042 credential-vault/open/resume work. Spotify pairing is deferred; no Spotify account/credentials are needed now.

## Isolated developer rehearsal

Use the existing locked Python environment, from repository root:

```powershell
$mediaMarkSimulationRoot = Join-Path (Get-Location) 'runtime/simulation-data'
.\backend\.venv\Scripts\python.exe -m mediamark.connectors.simulation --data-dir $mediaMarkSimulationRoot
```

The CLI refuses a nonempty unmarked directory; it cannot silently seed an existing user's database. It uses only synthetic IDs/times and prints counts/positions, never real paths/history. A repeated complete run is idempotent. `--interrupt-after 3` leaves an open synthetic prefix; the next service launch recovers it. Use a different `--run-id after-restart` for a new observation epoch after recovery. Close the desktop before running the CLI against the same root because both honor the database lease.

After staging the portable release, preview that isolated database:

```powershell
$env:MEDIAMARK_DATA_DIR = $mediaMarkSimulationRoot
& '.\runtime\portable\MediaMark Desktop\MediaMark.exe'
```

Remove the session-local environment override after closing the test app. This command is an intentional synthetic rehearsal; ordinary launch remains empty until a connector is explicitly enabled. Do not delete a lock file or copy only a live WAL database to bypass ownership.
