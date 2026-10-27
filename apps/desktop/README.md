# Desktop boundary

React + TypeScript + Vite + Tailwind and a Windows Tauri 2 shell are present. Rust owns sidecar bootstrap/process lifetime. React reads sanitized lifecycle status and obtains a memory-only API connection through two restricted native commands, then checks authenticated HTTP readiness. Database access and single-instance coordination are later work. Neither frontend nor Rust owns playback projection rules.

The screen identifies MediaMark and states that no collection is running. Browser mode says Desktop preview; native mode shows Ready only after the API responds to an authenticated readiness request. Storage is explicitly not configured. Bootstrap waits for completed main-page navigation to derive the exact allowed Origin; duplicate notifications cannot launch multiple sidecars. Session/progress data arrive after the simulation gate; full navigation is delivered incrementally through Phase 5.

From this directory with Node 22.22.2 and npm 10.9.7:

```powershell
npm.cmd ci
npm.cmd run dev
npm.cmd run build
npm.cmd run tauri -- info
```

The preview binds only `127.0.0.1:1420` and fails if occupied. `npm run build` includes strict TypeScript checking. Eleven Vitest/RTL client/UI tests use mocked IPC/fetch; they do not prove native rendering or real webview CORS. The production CSP permits dynamic HTTP ports only on `127.0.0.1`; token-bearing fetches disable redirects/cookies and never use browser storage. See [setup](../../docs/development/SETUP.md) and [API security](../../docs/architecture/API_SECURITY.md).

`src-tauri/Cargo.lock` pins native dependencies. The `test-fixtures` Cargo feature builds intentionally faulty test processes and must not be enabled for distribution. Native release builds use `npm run desktop:build -- -- --locked`; the extra separator passes `--locked` to Cargo. Generated sidecar binaries, resources, icons for unused platforms and test/build artifacts remain ignored. Only the Windows icon and its editable SVG source are versioned.
