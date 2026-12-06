# B-052a: Reduce buffering when skipping ahead

Date: 2026-11-26. Release v0.3.7. Scope: the user reports buffering after skipping ahead in local playback.

## Change

The ADR-026 compatibility path waits for a complete six-second H.264/AAC section at an uncached destination. Shorten it to two seconds and cancel abandoned HTTP segment requests without closing the playback stream. The shared converter checks cancellation while waiting and running and again before publication; abandoned partials never become playable output. Existing stream close, ownership/cache bounds, original identity, save/restore and immutable observations remain unchanged. Compatible files still use direct playback; unsupported MSE uses the previous fallback. See [ADR-027](../decisions/ADR-027-short-sections-and-abandoned-seeks.md).

Changed runtime files are `local_media/segments.py`, the pure owned-output clock helper `local_media/transport.py`, `local_media/service.py` and `api/local_media.py`. Contract tests and the generated-media browser scenario cover the shorter timeline, cancellation, sustained playback, repeated seeks, post-seek audio and bookmark restoration. No new runtime dependency, database migration or user setting is added. Packaging uses the same stable installer and application/data/vault identity.

## Measurements and checks

An isolated 1920x1080/25-fps testsrc2 H.264/E-AC-3 fixture measured six-second section conversion at 2.019/2.009 seconds versus 1.247/1.065 seconds for two-second sections. The 30-second source was generated and discarded under a temporary root; no user media was read. This converter-only comparison used no warmup and is not a p95. The initial 160x90 five-minute browser run measured a 924.988-ms far seek and 924.174-ms reopen (startup 2061.621 ms). That was an initial short-section candidate; final clock/preroll results follow below.


The sustained test exposed per-mux timestamp drift and recurring AAC startup gaps in the initial candidate. The final converter uses bounded 0.5-second decode preroll/0.4-second tail, trims both tracks, anchors PTS/DTS/PCR to one source-time clock and uses all-intra video for independently decodable retained frames. No per-section HLS discontinuity remains. Preroll adds conversion work; it is not played or recorded as watched history. Initial codec priming and frame quantization remain, without claiming sample-exact playback.

Final [raw measurements](../testing/performance/2026-11-26-seek-buffering.json): browser playable startup 1015.899 ms, new far seek 1935.574 ms, rapid scrub back to a buffered target 242.939 ms, reopen at the actual saved position 950.840 ms. The earlier final run measured 2067.399/1941.367/229.772/950.528 ms respectively; both are retained. These are local poll-confirmed observations, not p95 or controlled native paired comparisons. The previous v0.3.6 five-minute reference far seek was 2950.117 ms. Final generated-1080p two-second converter runs were 1.282/1.260/1.206 seconds, with validated transport and unchanged source.

PASS: 569 backend source cases in 38.13 seconds, including 19 section contract/API cases and eight pure transport cases. New cases cover request-disconnect cancellation during work, pre-cancelled queued work, no late publication, stream continuation, wraparound, PCR/DTS, malformed transport and preroll/tail trimming. Backend Ruff/format passes across 92 Python files. A broader scripts format check found pre-existing formatting in `scripts/validate_phase1.py`; it was left unchanged.

PASS: 78 frontend unit cases across 15 files, strict TypeScript, and all eleven browser scenarios (1.2 minutes). The extended scenario decodes more than 150 video frames over eight seconds and samples the tone 175 times at 40-ms intervals with zero quiet samples, then verifies cold/repeated seeks, post-seek audio, original-path progress and actual acknowledged bookmark restore. Earlier candidate failures were corrected rather than weakening these checks. This remains browser PCM/video evidence, not native speakers.

## Final distribution verification

Locked Tauri/NSIS packaging, strict TypeScript/Vite and seven fresh installer/frozen-sidecar cases pass (18.06 seconds). Backend total: 576 cases including source and final packaged checks. The frozen tests validate relocated bundled Python without system Python, transport generation/close and the retained complete-file fallback. No new dependency was resolved; the previous clean registry reinstall/remote-CI gate remains open. The existing lazy hls.js large-chunk warning is still visible, unchanged.

Canonical `dist/MediaMark-Setup.exe`: v0.3.7, 23,842,834 bytes, SHA-256 `7910bbc238d44a6f0e506c8693cecf27d9a1d27f50b397dbfc09fe22df32478e`. Normal close/install/restart is required; the installed application was not replaced automatically. Extraction/frozen tests do not prove an installed upgrade or native WebView2 acceptance. Rust unit/clippy, native-owner, installer wizard, clean-machine, physical speaker and exact user-file checks were not run for this slice.

Documentation/contract/schema-reference validation passes 376 artifact checks, 331 local link targets and the six-diagram inventory (not Mermaid rendering). Whitespace validation passes; Git's existing LF/CRLF notices remain.

## Limits

An uncached destination still needs local video/audio conversion. This reduces buffering rather than guaranteeing VLC-like instant seeks on every file. Small sections add process-launch overhead and depend on CPU/file complexity. Stereo/compatibility video-quality tradeoffs remain disclosed under ADR-026. Generated decoded PCM does not prove physical speakers or the user's exact file. Native installed/upgrade/clean-machine and remote CI gates remain open. User files/database/VLC settings/installed app were not modified; no commit or push was performed.
