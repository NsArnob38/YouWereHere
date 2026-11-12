# B-051: Title library and expanded player

2026-10-30, v0.3.0. User-requested addition under ADR-021 / FR-024/025.

## Delivered behavior

- Library shows one card per canonical imported show or movie, with search and title-type filters. Open a show for season selection and numerically sorted episodes, each with its own saved position and explicit MediaMark/VLC actions. Advanced catalog/match editing is collapsed by default.
- Grouping/counts, seasons, page cursors and adjacent episode lookup run against the stored collection, not a partial browser file page. Episode gaps and cross-season order are retained. No original filename, event or manual catalog choice is rewritten.
- Player adds back/forward ten seconds, 0.5–2× speed, actual time remaining, scoped keyboard shortcuts, manual Previous/Next episode, capability-gated picture-in-picture and local SRT/VTT captions with hide/show/remove. Native controls retain the only volume slider.
- Switching episodes pauses and drains/closes existing evidence first. Save failure prevents switching. Preparing compatible audio retains the original shared VLC bookmark identity. No autoplay/completion inference.
- Covers use decorative local SVG, not downloaded posters. No cloud service, metadata provider, schema migration or runtime dependency was added.

## Verification boundaries

All automated fixtures use isolated roots and synthetic titles/media. Browser IPC and file grants are mocked; the HTTP API/SQLite/publisher are real. Generated audio PCM verifies decoding, not physical speakers. User installed playback, caption rendering/PiP capability in native WebView2, upgrade wizard and clean-VM acceptance remain open. No user DB/vault/configuration or running app was modified; no commit/push requested.

## Executed validation

PASS: 412 backend cases excluding native-owner activation and installer payload; the updated local-media API subset was rerun after adding query/scope assertions (10 passed). The fresh installer-payload case and six frozen-sidecar cases then passed together (7 passed; 413 distinct backend cases overall). The payload check extracts without installing, verifies native/frontend payload hashes against the release, runs the relocated frozen backend with system Python removed from PATH, and exercises grouped reads, numeric details/neighbors, progress, generated E-AC-3 conversion and shutdown cleanup. No FFmpeg executable is shipped.

PASS: 63 frontend unit cases, six real-API browser scenarios, strict TypeScript/Vite, 14 Rust boundary/lifecycle cases, rustfmt, Clippy with warnings denied, Ruff/format (80 Python files), locked Python dependency resolution and installed dependency compatibility. Final shelf/detail styling was rerun through the browser scenario after visual fixes; desktop and 480-pixel shelf/detail screenshots and the synthetic player screenshot were inspected. Narrow views have no horizontal overflow. Browser PCM/cue tests remain separate from native speakers/caption rendering.

The design validator passed 286 artifact checks and 241 local link targets. It does not validate Mermaid rendering or application behavior. `git diff --check` passed; existing LF/CRLF notices are informational. Native-owner activation was deliberately excluded to avoid interacting with a running user instance. Remote CI, installer wizard/upgrade, signing and clean-machine execution were not performed.

## Artifact and next acceptance

Locked Tauri/NSIS v0.3.0 build passed through `scripts/Package-Desktop.ps1`. Canonical `dist/MediaMark-Setup.exe`: 23,643,924 bytes; SHA-256 `97643332cb1671cfb284445bb5feda8731829c314b59d84db357b151a781932e`. The seven installer/frozen cases above passed against this exact release. Product/data/vault identity stays stable. The user's installed/running app was not replaced.

Next: close MediaMark normally and run the same installer. Open Library, choose a show/season and play an episode; verify native sound/captions, ten-second seeks/speed and Previous/Next saved offsets, then continue the same file in VLC. Picture-in-picture appears only when the runtime reports capability; unsupported file/runtime combinations report failure. Existing installed/clean-VM/CI gates remain open. No additional connector is needed.
