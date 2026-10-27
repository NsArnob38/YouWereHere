# Development setup

Phase 2 / B-010–012. The native shell now supervises the authenticated FastAPI service. It starts no media collection. The persistent database is not implemented yet; readiness reports storage as not configured.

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

Vitest/jsdom/React Testing Library test local status and authenticated readiness requests using mocked IPC/fetch. Run `npm.cmd test` from `apps/desktop`. Backend tests cover security guards, source/frozen live HTTP, lifecycle and native process ownership. They do not test media behavior or database writes.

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

Tauri runs the sidecar freeze and Vite before launching the debug shell. The main page's completed-load event provides the exact process Origin; the sidecar binds an ephemeral loopback port and acknowledges actual API startup. The UI obtains its runtime credential through restricted IPC and checks authenticated `/api/v1/ready`. No token is printed or persisted. Startup timeout is 15 seconds after bootstrap; normal shutdown waits up to 5 seconds before owned forced cleanup. Debug uses the source-tree sidecar and is not a distribution test. No global frontend shell or filesystem capabilities are granted.

To produce a portable local release candidate and run the complete current checks:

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

Only GET `/health` and authenticated GET `/api/v1/ready` exist. Private protocol v2 reports a real port and rejects the v1 process-only handshake; rebuild both native shell and sidecar together. There is no separate unauthenticated backend launch command, environment token, Swagger route, or fixed API port. For service-boundary details and the error contract see [API security](../architecture/API_SECURITY.md).

A clean Windows VM without Python is still required to establish distribution support. The local PATH-isolation tests are a narrower result. A visual Ready/normal-window-close review remains unverified because the computer-use helper's native pipe was unavailable. See [B-011 evidence](../planning/B011_SIDECAR_REPORT.md) for exact limits. No NSIS installer, signing or clean-VM success is claimed.

Primary references checked for tool selection: [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/), [Vite Node requirements](https://vite.dev/guide/), [PyInstaller package metadata](https://pypi.org/project/pyinstaller/), [rustup installation directories](https://rust-lang.github.io/rustup/installation/index.html). Installed package/build results are the evidence for this repository's selected versions.
