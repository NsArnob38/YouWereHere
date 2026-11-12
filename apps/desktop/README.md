# Desktop boundary

React + TypeScript + Vite + Tailwind and a Windows Tauri 2 shell are present. Rust owns bootstrap/lifetime and supplies the local data root through private protocol v3. React receives a memory-only API connection after readiness; Python owns SQLite, migrations and transactions. Native single-instance handling activates the existing window, and restricted restart reuses only the supervised child's validated configuration. The database lease independently prevents competing writers.

Home reads stored sessions/progress with polling, pagination and truthful states. Library supports offline title/playable creation/edit/search and explicit source match confirmation. Normal launch seeds nothing and enables no player. Browser mode says Desktop preview; native Ready requires API/storage health. Fixed failures distinguish ownership/storage problems, and credentials are cleared/reacquired after restart. Bootstrap derives Origin after navigation; duplicate notifications cannot start multiple children.

Connections now lets the user explicitly enable VLC with a password held only for that connection lifetime. The form clears on submit; status and error fields contain no credential or raw media metadata. Disconnect stops observation without controlling VLC. Polling continues when viewing Home/Library only while explicitly enabled, and ends when disconnected or the app exits. Saved credentials and resume are not implemented. Follow the [connection guide](../../docs/development/VLC_CONNECTION.md); user desktop validation is separate from automated [adapter evidence](../../docs/planning/B041_VLC_ADAPTER_REPORT.md).

From this directory with Node 22.22.2 and npm 10.9.7:

```powershell
npm.cmd ci
npm.cmd run dev
npm.cmd run build
npm.cmd run tauri -- info
```

The preview binds `127.0.0.1:1420` and fails if occupied. Build includes strict TypeScript for UI and browser tests. Client/UI tests mock IPC/fetch; Playwright separately exercises real HTTP/SQLite/restart/catalog confirmation with only IPC mocked. Neither proves native rendering/CSP. CSP permits dynamic HTTP ports only on `127.0.0.1`; authenticated fetches disable redirects/cookies/storage. See [setup](../../docs/development/SETUP.md), [storage](../../docs/architecture/STORAGE.md) and [current evidence](../../docs/planning/FOUNDATION_READINESS.md).

`src-tauri/Cargo.lock` pins native dependencies. The `test-fixtures` Cargo feature builds intentionally faulty test processes and must not be enabled for distribution. User distribution is one setup EXE: run `powershell.exe -NoProfile -File scripts/Package-Desktop.ps1` from the repo root and use `dist/MediaMark-Setup.exe`; see [installation](../../docs/development/INSTALLATION.md). `desktop:package` builds NSIS; `desktop:build` without bundling remains a developer test command. The extra `-- --locked` separator forwards Cargo lock enforcement. Generated resources/builds remain ignored; do not create separately named portable user versions.

Local imports/player: `LocalFiles` reviews selected movie/episode references; `LocalPlayer` observes the HTML media element; `localMedia` bounds retry samples; `playbackHandoff` saves before VLC control. Rust `media.rs` grants exact imported-file asset scope. No directory wildcard or API token in media URLs. Codec support depends on WebView2; use VLC for unsupported formats. See [ADR-018](../../docs/decisions/ADR-018-local-import-and-playback.md).

v0.3.0: `LibraryBrowser` reads canonical grouped title pages and numeric season details; advanced catalog tools remain collapsed in `Library`. `PlayerTools` owns seek/speed/scoped shortcuts, supported PiP and bounded session-only text captions. `LocalPlayer` saves/closes before manual episode selection. See [ADR-021](../../docs/decisions/ADR-021-grouped-library-and-player-tools.md) and [B-051 validation](../../docs/planning/B051_LIBRARY_PLAYER_REPORT.md). Native WebView2/installed acceptance is separate from browser fixtures.
