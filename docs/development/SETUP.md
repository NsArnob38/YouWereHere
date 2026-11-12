# Development setup

Phase 2 / B-010–013. The native shell supervises authenticated FastAPI and guarded SQLite storage. Readiness requires API and storage checks. No media collection or playback ingestion runs yet.

## Verified environment

Verified 2026-10-27 on Windows x64:

| Tool | Observed version / status |
|---|---|
| Python | 3.14.2 via `py -3.14`; selected baseline in `backend/.python-version` |
| Default `python` | 3.11.9; do not use for backend setup |
| Node / npm | 22.22.2 / 10.9.7; declared in desktop manifest; Node also in `.node-version` |
| uv | 0.13.6 in the root tooling `.venv` |
| MSVC | 14.50.35717 installed with Visual Studio Community 2026 (18.3.11512.155) |
| Windows SDK | 10.0.26100.0 installed |
| WebView2 | 155.0.4283.62; confirmed by Tauri CLI |
| Rust / Cargo / rustup | 1.99.1 / 1.99.1 / 1.29.2, installed locally under ignored `runtime/toolchains` |

The package's Python 3.12+ floor is retained; only Python 3.14.2 has been executed. No global Python/npm packages were installed during B-010. Rust files are local to this project and the global PATH was not changed. The installed Python patch level is an observed local baseline, not a claim that it is the latest patch.

## Python dependencies

From the repository root, create a separate tool environment for pinned uv, then let uv manage the backend environment:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.6
.\.venv\Scripts\uv.exe sync --project backend --locked --all-groups --python 3.14.2 --python-preference only-system --link-mode copy
.\.venv\Scripts\uv.exe pip check --python backend/.venv/Scripts/python.exe
.\backend\.venv\Scripts\python.exe scripts/validate_phase1.py
.\backend\.venv\Scripts\ruff.exe check backend/mediamark
.\.venv\Scripts\uv.exe build --project backend --out-dir backend/dist
```

`backend/uv.lock` records transitive versions and artifact hashes using the public PyPI index. Direct dependencies and build backend are pinned in `pyproject.toml`. `--locked` rejects manifest/lock drift; do not regenerate the lock during routine setup. `--all-groups` includes test tools and PyInstaller for the next spike. The root `.venv` is only tooling; `backend/.venv` contains application dependencies. Both and build artifacts are ignored by Git. No activation or execution-policy change is needed.

For intentional dependency updates only:

```powershell
.\.venv\Scripts\uv.exe lock --project backend --python 3.14.2 --python-preference only-system
```

Review the manifest and lock diff and rerun compatibility/build checks. Do not assume a successful dependency install proves application functionality or packaged distribution.

## Frontend dependencies and preview

```powershell
Set-Location apps/desktop
npm.cmd ci
npm.cmd run typecheck
npm.cmd run build
npm.cmd run dev
```

Open `http://127.0.0.1:1420` after the development server reports ready. The page is a static foundation screen, not a connected dashboard. Stop with Ctrl+C. Assets/fonts are local; no remote history or metadata requests are made. `package-lock.json` is committed source for reproducible installs; `node_modules` and `dist` are ignored. Engine checks reject untested Node/npm major versions.

Vitest/RTL test status/storage readiness with mocked IPC/fetch. Backend tests now include real SQLAlchemy/Alembic databases, write denial, commit/rollback, restart, backup and process-crash recovery. These are storage tests, not playback/event behavior.

## Project-local Rust and native prerequisites

Rust was initially missing. B-010 installed it under ignored `runtime/toolchains` using rustup's documented custom installation directories. On a fresh checkout, provision it from the repository root:

```powershell
$mediaMarkRustRoot = Join-Path (Get-Location) 'runtime/toolchains'
New-Item -ItemType Directory -Force -Path $mediaMarkRustRoot | Out-Null
Invoke-WebRequest -Uri 'https://win.rustup.rs/x86_64' -OutFile (Join-Path $mediaMarkRustRoot 'rustup-init.exe')
$env:CARGO_HOME = Join-Path $mediaMarkRustRoot 'cargo'
$env:RUSTUP_HOME = Join-Path $mediaMarkRustRoot 'rustup'
& (Join-Path $mediaMarkRustRoot 'rustup-init.exe') -y --no-modify-path --profile minimal --default-host x86_64-pc-windows-msvc --default-toolchain 1.99.1
```

In each new PowerShell session, enable only that session's project toolchain:

```powershell
. .\scripts\Use-ProjectRust.ps1
rustc --version
cargo --version
rustup show
npm.cmd --prefix apps/desktop run tauri -- info
```

`rust-toolchain.toml` pins Rust 1.99.1 and the `x86_64-pc-windows-msvc` target; do not select the GNU target by accident. Tauri CLI now reports all environment prerequisites available. A disposable Rust program compiled, linked with MSVC, and executed successfully. This proves the local compiler/linker path, not a Tauri application build. The CLI can exit zero with missing prerequisites, so inspect diagnostics rather than exit status alone. `Cargo.lock` arrives with the native project in B-011.

## Native development, release and tests

From the repository root after Python/frontend setup:

```powershell
. .\scripts\Use-ProjectRust.ps1
npm.cmd --prefix apps/desktop run desktop:dev
```

Tauri runs the freeze/Vite before launching. Completed main-page navigation provides Origin; Tauri also sends the application-local data root through private protocol v3. The sidecar acquires a database lease, validates/migrates storage, then starts loopback HTTP. The UI's authenticated readiness check requires storage ready. No token is printed or persisted. Rust has a 15 s bootstrap-readiness budget and 5 s shutdown fallback; large migration/backup workloads still need profiling. Debug uses source staging and is not a distribution test.

For isolated manual development, set a non-secret absolute data-root override in that PowerShell session before launching:

```powershell
$env:MEDIAMARK_DATA_DIR = Join-Path (Get-Location) 'runtime/dev-data'
npm.cmd --prefix apps/desktop run desktop:dev
```

This does not change global settings. Normal launches without the override use the OS application-local directory. Native integration tests always supply temporary roots and never inspect the user's database. The database file is `mediamark.sqlite3`; keep any WAL/SHM/journal files with it. If the main file is missing but those files remain, startup stops for recovery rather than creating an empty replacement.

For the user-facing single installer, run `powershell.exe -NoProfile -File scripts/Package-Desktop.ps1`; distribute only `dist/MediaMark-Setup.exe` and open the installed MediaMark through Start. See [installation](INSTALLATION.md). The following portable workflow is for developer smoke/VM testing only, not separate user versions. Close any copy running from the test staging target first.

To prepare that developer test layout and run current checks:

```powershell
. .\scripts\Use-ProjectRust.ps1
npm.cmd --prefix apps/desktop run desktop:build -- -- --locked
powershell.exe -NoProfile -File scripts/Stage-Portable.ps1
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --locked --features test-fixtures
cargo clippy --manifest-path apps/desktop/src-tauri/Cargo.toml --locked --all-targets --features test-fixtures -- -D warnings
cargo fmt --manifest-path apps/desktop/src-tauri/Cargo.toml -- --check
npm.cmd --prefix apps/desktop test
```

The first native build downloads locked Rust dependencies. Only direct OS prerequisites and dependency installation need internet. `-- --locked` after the npm separator forwards Cargo's lock enforcement through Tauri. Python packaging uses the existing locked environment; generated binary/runtime directories are replaced only after absolute-path checks.

The executable is `runtime/portable/MediaMark Desktop/MediaMark.exe`. Keep `mediamark-sidecar.exe` and `_internal` beside it. The stage contains no source interpreter lookup, database or credentials. Its layout is independent of working directory. Integration tests need the current staged release; build/stage before the full pytest suite. For quick source-only checks use `.\backend\.venv\Scripts\python.exe -m pytest backend/tests/api backend/tests/unit -q`.

The service now has authenticated playback/query/catalog routes described in [the pipeline contract](../architecture/PLAYBACK_PIPELINE.md). Private protocol v3 requires a data root and rejects v1/v2; rebuild shell and sidecar together. Readiness shows `storage=ready` after real checks; storage failure is 503 or a fixed startup status. Native single-instance handling and the OS lease prevent competing collectors. There is no environment token, Swagger route, fixed API port or public write API. See [API security](../architecture/API_SECURITY.md) and [storage/recovery](../architecture/STORAGE.md) for guarded migrations and verified new-copy restore.

For an isolated synthetic desktop rehearsal, follow [foundation readiness](../planning/FOUNDATION_READINESS.md). Browser end-to-end testing uses `npm.cmd --prefix apps/desktop run test:e2e` after installing the pinned Chromium through local Playwright; set `PLAYWRIGHT_BROWSERS_PATH` to `runtime/playwright` to keep downloads project-local. The Windows workflow documents clean-checkout setup and checks; it has not run remotely yet. The first live player dependency is the explicit [VLC read probe](VLC_CONNECTION.md), not Spotify pairing.

A clean Windows VM without Python is still required to establish distribution support. The local PATH-isolation tests are a narrower result. A visual Ready/normal-window-close review remains unverified because the computer-use helper's native pipe was unavailable. See [B-011 evidence](../planning/B011_SIDECAR_REPORT.md) for exact limits. No NSIS installer, signing or clean-VM success is claimed.

B-041 includes httpx 0.28.1 as runtime dependency (previously dev-only) for the opt-in VLC adapter; resync the updated locked environment before rebuilding. Rebuild/stage shell and sidecar together, then use Connections in the desktop app to enter the VLC HTTP password locally. It is not saved and collection remains off on restart. See [current VLC setup](VLC_CONNECTION.md) and [adapter evidence](../planning/B041_VLC_ADAPTER_REPORT.md). Tests never use that user password or the user's data root.

Primary references checked for tool selection: [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/), [Vite Node requirements](https://vite.dev/guide/), [PyInstaller package metadata](https://pypi.org/project/pyinstaller/), [rustup installation directories](https://rust-lang.github.io/rustup/installation/index.html). Installed package/build results are the evidence for this repository's selected versions.

## Audio codec fixtures

The pinned development dependency `imageio-ffmpeg==0.6.0` supplies FFmpeg for generated H.264/E-AC-3 regression fixtures only. Sync all groups with the locked command above. The packaged app does not import this module or include its binary; playback compatibility uses installed VLC. Real converter/browser regression needs VLC in a standard Windows install directory and uses isolated synthetic media/configuration.

## Isolated performance probe

Run backend/.venv/Scripts/python.exe scripts/benchmark_playback.py --events 100000 --session-events 200 --samples 30 from the repository root; repeat with --session-events 10000 for long sessions. The command always owns a temporary database, ignores normal data overrides and seeds synthetic canonical fixtures only. It performs no connector/native launch. Fixture generation is excluded from timing; no directory argument or real-history export is supported. Record the JSON measurements, actual cadence and machine environment with any performance claim.
