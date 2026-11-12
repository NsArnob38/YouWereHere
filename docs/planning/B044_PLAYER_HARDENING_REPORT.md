# B-044a: Player lifecycle hardening

2026-11-11, v0.3.1. Bounded continuation of B-044 under ADR-022; FR-020/025, NFR-004/010/011.

## Changes

- Closing cancels pending client preparation, waits for an already-issued startup and closes its exact session before completing or handing off. Failed cleanup remains retryable with the same session ID.
- Unmounted activation cannot start a fresh epoch after draining an old one, or publish observations if an already-issued start returns late.
- Repeated playing notifications during an activation no longer pause the media or create another epoch.
- Retry saving requires confirmed metadata restore. Saved positions at duration restore without zero; beyond-duration/invalid-duration failures preserve the bookmark and explain the limitation.
- EOF says saving while evidence is queued, rather than claiming an unverified durable result.

Files: LocalPlayer.tsx and its tests; the existing real-API playback browser scenario; release version manifests/lockfiles; ADR-022, requirements/test traceability, backlog/progress and installation/release notes. No backend/domain/schema or dependency change. No user data, credentials, VLC preferences or running installation is touched.

## Evidence and remaining work

Eight added unit cases include six initially failing regressions reproduced before the fix. All automated media/history use isolated synthetic fixtures. Executed final checks and installer evidence follow below. Native WebView2/audio/subtitle/PiP, installed wizard/upgrade, clean-machine and remote-CI gates remain open. Full B-044 performance/accessibility/logging assessment is not closed by this player correction.

## Executed validation

PASS: 71 frontend unit cases, strict TypeScript/Vite, and all six real-API browser scenarios on the final source. The expanded generated-WAV case additionally passed three consecutive runs after the activation correction, including held startup/close, exact-duration restore, PCM, seek/rate, captions and unchanged original progress identity.

One intermediate browser run stalled during initial playback. A stronger unit assertion independently reproduced the old pause on repeated playing during pending activation. That behavior was corrected; both the repeat run and final full browser run passed. This is local regression evidence, not a claim that every native buffering/codec condition is covered.

The locked v0.3.1 Tauri/NSIS release build passed. The fresh installer payload and frozen-runtime checks are recorded after completion below. Full backend source tests, native-owner activation and Rust unit/Clippy suites were not rerun: backend/Rust behavior did not change, and native-owner testing could interfere with a running user instance. Earlier counts remain historical rather than newly executed evidence. No backend schema/migration tests were needed for this frontend-only correction.

PASS: seven installer-payload/frozen-sidecar cases in 16.22 seconds against the fresh release. Read-only payload extraction verified frontend/native bytes against release output and exercised the relocated backend with system Python removed from PATH, grouped library/neighbors, persisted synthetic history and generated E-AC-3 conversion/cleanup. No installed app or registry was modified. `dist/MediaMark-Setup.exe` is 23,645,703 bytes; SHA-256 `6faa7a995f738025e8aa95e9420be9ac8dbe14b36a4937960ea888b3f278f5ab`. Product identity, data directory and credential namespace are unchanged.

Design/link checks and `git diff --check` pass. These are artifact checks, not Mermaid render/native acceptance. No commit or push was performed.

## User handoff

Close MediaMark normally and install the same `dist/MediaMark-Setup.exe`; launch MediaMark from Start. Use one local episode to check sound, pause/seek, save/reopen at the same position, then explicit Save & continue in VLC. Also try closing while a file is loading. Report whether sound and both-player progress work, and any visible error. No password, new VLC connection setup or personal media upload is needed. These installed/hardware observations require the user; automation has used isolated generated media only.
