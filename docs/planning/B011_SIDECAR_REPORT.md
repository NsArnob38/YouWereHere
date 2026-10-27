# B-011 sidecar feasibility and lifecycle evidence

Date: 2026-10-27. Status: **local implementation verified; clean-machine packaging gate open**. This is a bounded process/packaging spike, not a media backend release.

Historical B-011/protocol-v1 record. B-012 supersedes process-only readiness with the [authenticated HTTP service](B012_API_REPORT.md) and protocol v2; counts below describe the B-011 run, not the current suite. The open clean-VM/visual gates remain.

## Files and resulting behavior

| Area | Main artifacts |
|---|---|
| Python process | `backend/mediamark/sidecar.py`; strict bootstrap/shutdown models, bounded frames, no secret echo, EOF cleanup |
| Python tests | `backend/tests/unit/test_sidecar_protocol.py`, `backend/tests/integration/test_frozen_sidecar.py`, `test_native_owner.py` |
| Native shell | `apps/desktop/src-tauri/Cargo.toml`, `Cargo.lock`, `build.rs`, `tauri.conf.json`, `src/main.rs`, `src/lib.rs`, `src/supervisor.rs`, `src/job.rs` |
| Access controls/assets | `capabilities/main.json`, `permissions/status.toml`, editable `icons/icon.svg` and generated Windows `icon.ico` |
| Rust tests | `tests/sidecar_lifecycle.rs`, test-feature-only `tests/support/fixture.rs` |
| Frontend | `src/LocalServiceStatus.tsx`, its test file, and App integration; npm native build/development scripts |
| Packaging tools | `scripts/Build-Sidecar.ps1`, `scripts/Stage-Portable.ps1`; generated executables/runtime stay ignored |
| Design/status | [protocol](../architecture/SIDECAR_PROTOCOL.md), [ADR-006](../decisions/ADR-006-sidecar-lifecycle-spike.md), setup/backlog/test-plan/progress updates |

Rust launches the bundled Python executable, assigns ownership with a Windows Job Object, sends cryptographic token/nonce on private stdin, validates readiness, and exposes only sanitized lifecycle status. Normal child shutdown is private and bounded; forced owner exit closes the job. The UI has Starting/Ready/Unavailable states and distinguishes browser preview. No HTTP endpoint, database, player monitoring, filesystem scan, telemetry or external history transmission exists.

The readiness message has no port: none is listening. It proves only protocol/lifecycle readiness. The next API/storage changes must add real readiness checks before extending its meaning.

## Environment and commands actually executed

Windows x64; Python 3.14.2; PyInstaller 6.22.3; Pydantic 2.14.1; Rust/Cargo 1.99.1; MSVC 14.50.35717; WebView2 155.0.4283.62; Node 22.22.2/npm 10.9.7. Rust Tauri is 2.12.5, tauri-build 2.7.4, JavaScript API/CLI 2.12.4. Direct versions and transitive locks are checked into the source tree as development artifacts.

| Validation | Observed result |
|---|---|
| `powershell.exe -NoProfile -File scripts/Build-Sidecar.ps1` | PASS: directory-mode Windows sidecar with Python DLL, standard library, Pydantic native/runtime files. |
| `npm.cmd --prefix apps/desktop run desktop:build -- -- --locked` | PASS: strict TypeScript + Vite and release native executable built with Cargo lock enforcement. NSIS generation intentionally not invoked. |
| `powershell.exe -NoProfile -File scripts/Stage-Portable.ps1` | PASS: app, sidecar and `_internal` resources staged in `runtime/portable/MediaMark Desktop`. |
| `python -m pytest backend/tests -q` using locked backend interpreter | PASS: **16 tests**: source protocol validation/EOF/shutdown, frozen bootstrap rejection/relocation, native release owner/child cleanup. |
| `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --locked --features test-fixtures` | PASS: **six lifecycle integration tests**, real frozen child and deliberately faulty test processes. Zero-test harnesses are not counted as tests. |
| `cargo clippy ... --all-targets --features test-fixtures -- -D warnings` | PASS: no warnings. |
| `cargo fmt ... -- --check` | PASS. |
| Ruff check/format on `backend/mediamark backend/tests` | PASS. |
| `npm test` in desktop | PASS: **five tests** for preview/no IPC, startup/readiness, unexpected exit, IPC error, unmount cleanup. IPC is mocked. |
| Production frontend build | PASS: local assets/CSS/JS bundled; no remote fonts/assets required. |

Final artifact validation passes **100 checks**, including 55 local document links. Full source whitespace validation passes for **77 text files** (the binary icon excluded). Source inventory contains no generated runtimes, environments or executables, and no MediaMark/sidecar/fixture processes remained after the tests.

## What the runtime tests prove

- A frozen executable runs outside the source tree, including a Unicode/spaces path, from an unrelated working directory with Python removed from PATH and PYTHONHOME/PYTHONPATH unset. It reports `frozen=true` and does not echo its token.
- The native release app in a path containing spaces starts one packaged sidecar using its release resource layout with Python absent from PATH. After abrupt app termination, the child is gone within the test's 5 s cleanup bound.
- Rust supervisor tests exercise graceful child shutdown, missing executable, 150 ms readiness timeout, wrong nonce, oversized readiness, 100 ms forced shutdown of a nonresponsive fixture, abrupt owner kill and survival of an unrelated independently spawned process.
- Source protocol tests explicitly reject boolean/float versions after discovering that Pydantic `Literal[1]` accepted them. Invalid or oversized bootstrap emits no readiness or leaked content.

The tests use owned PIDs/handles for cleanup; no image-name-based mass termination. Native smoke only reads process inventory and tests ownership; it makes no UI assertions. Initial compile/setup errors (missing mandatory Windows icon, library/PDB name collision) were fixed and subsequent native checks pass.

## Open evidence gates

1. **Clean VM without Python:** not available/configured for this run. Developer-machine PATH isolation is insufficient to prove independence from all installed system components. Copy the entire portable directory to a clean Windows VM, with network unavailable, record OS/WebView2/MSVC runtime availability, launch, verify readiness, close/reopen, then kill the owner and inspect cleanup.
2. **Rendered native status and normal window close:** not verified. Computer-use initialization succeeded but the first native inventory call failed: `Computer Use native pipe is unavailable ... The system cannot find the file specified. (os error 2)`. No screenshot, successful IPC rendering, or native window-close interaction is claimed. Source-level event wiring and graceful subprocess shutdown are narrower evidence.
3. **Release distribution:** NSIS installer, signing, clean-machine prerequisite installation and full FastAPI/SQLAlchemy/Alembic frozen dependency closure are untested. This probe imports Pydantic, not the future service modules. Repeat packaging tests as those are introduced.
4. **Later lifecycle scope:** single-instance locking, complete API/storage readiness, user-facing retry and persisted recovery remain B-012/013/018. No collection runs after app exit because this spike performs no collection at all.

These open gates prevent marking packaging release-ready. The Phase 2 plan permits API work to proceed while clean-machine evidence remains explicitly open. Next bounded implementation item is B-012 authenticated loopback API/security.
