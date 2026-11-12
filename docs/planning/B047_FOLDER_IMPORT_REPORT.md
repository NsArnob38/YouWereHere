# B-047: Folder import and filename cleanup

2026-10-30. Decision: [ADR-019](../decisions/ADR-019-reviewed-folder-imports.md). Requirements: FR-021, extending FR-019.

Library now offers Add folder, including supported files in subfolders. Review detects series/season/episode, removes release-quality suffixes from display labels and sorts numerically. Example: `Neon Genesis Evangelion S01E01 1080p Bluray FLAC 2.0 x265 - Ryuuga.mkv` -> series `Neon Genesis Evangelion`, season 1, episode 1, label `Neon Genesis Evangelion — S01E01`.

The review allows title/type/show/season/episode edits and retains manual numbering. Actual episode numbers/gaps and multiple shows/seasons persist across bounded chunks. Unique exact series names are reused; ambiguous existing names fail safely. Confirmed/manual choices and original files are preserved. The library's SQL pagination follows title/season/episode ordering instead of UUID order.

Each folder walk is explicit and bounded (1,000 files, 20,000 entries, 24 nested levels), skips linked/inaccessible entries and reports truncation. Requests remain <=50 files and <=16 KiB; failed chunks retain remaining review rows and report prior successes. No background watcher, file rename, automatic external match, remote metadata or migration is included.

## Acceptance

Close MediaMark, update using the same `dist/MediaMark-Setup.exe`, then Library -> Add folder. Review detected labels/numbers before Add selected files. If a filename lacks an explicit season/episode marker or represents multiple episodes, correct it manually. For very large folders, select smaller subfolders when a limit is reported. Existing confirmed imports keep their prior labels; edit the existing catalog to change those intentionally.

Source validation passed: 406 backend tests (native-owner activation smoke excluded to avoid the user's live application), 57 frontend tests, four browser scenarios and 14 Rust tests (four media/traversal, ten lifecycle). The folder browser test uses synthetic media, mocked picker results and real HTTP/SQLite, verifies cleaned labels/multiple seasons/numeric order after reload. Native Rust tests walk actual generated trees and verify recursive extension filtering, 1,000-file truncation, depth limits and nonlocal path rejection. Parser/batch tests include the requested example, gaps, numeric order, alternate markers, specials, Unicode, ambiguous episodes and UTF-8/count chunk limits. UI tests verify visible partial success and retrying only retained rows.

A broader playback test exposed races in cancelled StrictMode preparation and heartbeats during activation. Both were corrected and covered by focused unit tests; the complete browser suite then passed. No failing test was removed. TypeScript/Vite, Ruff/format (76 Python files), rustfmt, Clippy with warnings denied, 268 artifact checks/223 local links and Git whitespace checks pass. The synthetic folder-review screenshot was visually inspected; native dialog visuals are not inferred from it.

Packaging results are appended below after the final build. Native folder-dialog visuals, installed upgrade, native codec playback and clean-VM acceptance remain separate gates.

## Packaged verification

Final locked v0.2.1 NSIS build passed and staged the same `dist/MediaMark-Setup.exe` (23,623,534 bytes; SHA-256 `d2be8364d3302f7a4bfbf9d44a9ec2b80d4a8ac72476d8a420003dc5628e996e`). Read-only installer payload/extracted-runtime test passed, including strict per-file episode numbers and numerical ordering from the packaged backend without system Python. Six fresh frozen-runtime tests passed. The installer was not executed over the user's running app. No commit/push, user-media rename, database inspection or settings changes were performed.

Native folder-dialog visual acceptance, actual installed upgrade, native codec matrix, clean-VM and remote-CI gates remain open. The parser provides reviewed local labels, not verified external metadata.
