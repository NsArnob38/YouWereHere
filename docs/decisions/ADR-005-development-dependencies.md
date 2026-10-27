# ADR-005: Explicit interpreter and locked development dependencies

Date: 2026-10-27. Status: accepted and verified for B-010; packaged-application gate remains open.

Context: The default Python is 3.11, below the specification floor, but Python 3.14.2 is installed. Node 22.22.2 is present. Global changes merely to scaffold would be unnecessary, and unconstrained dependencies would make later failures difficult to reproduce.

Decision: Use the installed Python 3.14.2 explicitly, retain a Python 3.12+ package floor and record that lower minors are not executed. Use pinned uv 0.13.6 in a root tooling venv and a separate backend environment. Commit `uv.lock`, exact direct dependencies and pinned hatchling. Pin the frontend's direct dependencies and npm lock with Node/npm engine checks. Use React 19, TypeScript 7, Vite 8, Tailwind 4 and Tauri 2 JavaScript packages after actual local resolution/build checks. Install initially missing Rust only under ignored project runtime storage, with no global PATH change; pin 1.99.1/MSVC in `rust-toolchain.toml` and enable it through a per-session helper. No global Python/npm packages are installed.

Consequences: Clean installs can reject manifest/lock drift. Backend package and browser build are verified independently. PyInstaller is installed only as a development packaging group; installation is not proof of a frozen sidecar. A Rust MSVC compiler/linker probe passes, but B-011's Tauri/clean-VM gates remain open. Upcoming API tests use httpx AsyncClient/ASGITransport because the selected Starlette release deprecates its old httpx TestClient path. Update locks intentionally and rerun the affected compatibility checks rather than relying on floating latest versions.
