# B-042: Verified VLC open/resume

2026-10-30. Implemented v0.1.1 through the existing single installer. Identifier/data root/vault remain unchanged; no schema migration or history rewrite.

Changed: typed saved-target repository read; scoped bodyless resume route; `connectors/vlc/resume.py` file validation, standard-profile launcher and observed pause/seek/play verification; transport command/redacted diagnostics; serialized worker/control cancellation and fresh observation boundaries; explicit native player breakaway; ID-only UI Resume buttons; version/lock metadata and tests. See [ADR-017](../decisions/ADR-017-verified-vlc-resume.md).

Only an enabled remembered setup launches missing VLC. Session-only mode needs VLC already open. Saved path/position must exist; uncertain controls are never automatically replayed. File/offset/projection changes arise only through ordinary observations, not command assumptions. No controlled pause/seek time is credited as playback. Failure can leave the selected file open/paused; the UI gives fixed guidance and never private exception text.

## Evidence

Real VLC 3.0.23 test: generated silent WAV with spaces, ampersand, plus and Unicode, isolated preferences/credentials/SQLite root and owned process cleanup. Verify same-input seek to 23 seconds, persisted fresh snapshot, closed-player launch via an injected isolated launcher, observed resume and subsequent service/database reopen. No user VLC profile is launched/configured by tests. Production launch flags have a separate synthetic process check.

Boundary tests cover path/source/key/missing/directory/unsafe paths, ownership before credentials, command-URL redaction, integer-second units, reuse without duplicate enqueue, failed seek/out-of-range/cancellation and scoped ID-only requests. Frontend tests cover explicit click, missing-file guidance, unknown path/position and repeated-click prevention. Browser fixtures verify bodyless Resume and verified status; real player behavior is a separate integration test.

Targeted checks: 10 Python resume/real-VLC cases, 46 frontend tests, two browser scenarios and 10 Rust lifecycle cases pass. Native cases include explicit player survival plus normal/forced/abrupt backend cleanup. Full fresh-build results are recorded in current progress after completion.

Final fresh-build regression: **397 backend tests passed** in 59.45 s, with the native-owner smoke explicitly excluded during the user's session; **46 frontend**, **2 browser**, **10 Rust lifecycle** cases pass. Additional final real-VLC test passes with a stopped, cold-launched player receiving the actual HTTP file-open URI. Clippy (warnings denied), Rustfmt, Ruff/format (69 files), TypeScript/Vite and locked frozen/native/NSIS **v0.1.1** build pass. Read-only installer extraction/runtime proof is included. The same canonical installer was updated; no actual install/upgrade or user data access. Browser screenshot review confirms the new buttons/status, separately from native acceptance.

Final artifact validation: **252 checks / 207 local links**; Git whitespace check exit 0. Canonical installer: **23,358,397 bytes**. Full compressed-video/native/installer acceptance is not inferred from these checks.

## Open gates

Tests never touch the user's media/history/credentials/preferences. Close MediaMark, install the updated single setup and choose **Resume in VLC** on a local item. Installed/native UX and real compressed-video/keyframe/EOF cases still need verification; generated WAV success is narrower. Custom VLC installs require manual launch. Installer wizard/upgrade, clean-VM, full native accessibility and remote CI remain open. No commit/push.
