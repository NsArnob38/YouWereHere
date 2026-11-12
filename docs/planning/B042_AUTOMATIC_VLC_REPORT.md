# B-042a: Remembered automatic VLC tracking

User confirmation, 2026-10-29: “ok automatic tracking works”. This closes the reported basic automatic-tracking setup dependency; it is not evidence for every seek/restart/EOF/native lifecycle scenario. The user now prioritizes [frontend development](B043_FRONTEND_REPORT.md) before B-042 resume.

2026-10-29. Implemented locally following the user's request to open VLC normally and see filename/directory/progress without repeating connection setup. This splits remembered tracking from B-042; open/resume remains pending.

## Delivered

- `connectors/vlc/automatic.py`: explicit remembered consent, root-scoped credential identity, strict bounded nonsecret settings, startup restore, persisted Pause, Forget and shutdown semantics.
- `credentials.py`: typed vault port and Windows Generic credential read/write/delete/free with current-user, local-machine persistence. No secret fallback files or enumeration.
- `preferences.py`: native closed-VLC guard and explicit one-time standard-profile configuration. Preserves VLC's existing password, unrelated settings/interfaces, BOM and newline style; rejects duplicate settings/concurrent edits and uses atomic replacement. Never implicitly launches/controls the user's player.
- Startup/API/Connections: authenticated setup/start/forget, exact preflights, fixed diagnostics, cleared password input, remembered controls, quiet waiting caption and a session-only troubleshooting option. Default flow is one-time automatic setup.
- Observation/worker/intake/repository: file path follows pending evidence through retries; metadata and projections commit atomically. Existing source-asset `file_path` avoids a migration. Canonical events/hashes, duplicate evidence, selected-session progress and manual identity protection remain intact.
- Home shows observed filename/folder/full path as text in File details. No shell execution/directory browsing. Existing entries gain details when their file is observed again.
- [ADR-014](../decisions/ADR-014-remembered-vlc-tracking.md), SRS FR-018, engineering rules, backlog, architecture/test documents and [VLC guide](../development/VLC_CONNECTION.md) record the changed consent/privacy boundary.

## Validation

- Final fresh-build backend regression: `backend/.venv/Scripts/python.exe -m pytest backend/tests --ignore=backend/tests/integration/test_native_owner.py -q`: **387 passed in 29.78 seconds**, including preservation of the saved endpoint during session-only troubleshooting. Native single-instance smoke explicitly excluded to avoid interfering with the user's open MediaMark; that gate remains separate.
- New isolated tests cover consent restore/Pause/Forget, missing vault credentials, malformed/duplicate settings, config/password preservation, running-player/concurrent-edit rejection, vault failure, scoped/sanitized API and CORS, immutable duplicates/manual titles and path validation.
- **Real Windows Credential Manager** round-trip passes with a unique synthetic test target, removed in `finally`; no user credential enumeration/access.
- **Real VLC 3.0.23**, generated silent WAV, isolated `vlcrc`/SQLite: normal launch without HTTP flags/password arguments -> automatic observation/file details -> owned player restart -> reconnect -> database/service reopen -> remembered reconnect. Also checks the real native process guard. Cleanup targets only the owned process. This proves source-runtime integration separately from the user's packaged desktop setup.
- Frontend: **35 passed**. Real-API browser workflow: **1 passed**, including session-mode credential clearing and port-owner rejection. Browser tests use session mode to avoid accessing real preferences/vault.
- Ruff, formatting, TypeScript/Vite, frozen sidecar and locked Tauri release builds pass; final staging/artifact results are recorded in Phase 2 progress.

## Remaining checks and limits

User action: close the older app and VLC once, launch `runtime/portable/MediaMark Automatic Tracking/MediaMark.exe`, open Connections and select **Set up automatic tracking** with the existing VLC password. Then open VLC normally, inspect Home file details, close/reopen VLC and restart MediaMark. Implementation/tests did not read or modify the user's VLC preferences, vault credential, media or database.

Tracking requires MediaMark running. Standard Windows VLC profile/single loopback endpoint only; no Spotify/other-player support, Windows startup/service, parallel-player discovery, resume control or inferred EOF completion. Password changes require setup again. A partial cross-resource setup failure leaves collection disabled but may leave safe VLC settings/a credential saved; retry is safe. Pause/Forget do not undo VLC's own HTTP settings; UI and guide disclose this. Native visual/window-close, clean-VM and remote CI remain open. No commit/push performed.
