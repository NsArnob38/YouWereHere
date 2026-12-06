# B-052 on-demand local playback

Date: 2026-11-26. Release: v0.3.6. User-reported issue: the local player takes much longer to open than VLC. The user could not identify the displayed startup stage; no claim is made that the exact current user file has been retested.

## Cause and change

The compatibility path for H.264 MKV with E-AC-3/AC-3/DTS waits for a complete AAC MP4 copy before exposing it to the player, then removes it on app exit. A generated five-minute H.264/E-AC-3 fixture took 23.948 seconds to convert locally. This is whole-file conversion latency, separate from the earlier history/projection optimization.

Under [ADR-026](../decisions/ADR-026-on-demand-compatible-playback.md), supported MSE runtimes now request six-second local H.264/AAC transport-stream sections on demand. The player loads or seeks directly to the requested part; it does not prepare the intervening movie. Pinned, locally bundled hls.js manages the original full timeline. It is lazy-loaded only for the compatibility path and uses no worker/CDN. Compatible files retain direct asset playback; runtimes without MSE retain the old complete-MP4 fallback.

The compatibility rendition re-encodes short video sections with VLC x264 ultrafast/zerolatency and stereo AAC. This creates independent seekable sections and may change video quality; original files remain unchanged. This supersedes the copy-video-only rule for the new fast path, not for the old fallback. Embedded subtitle/audio-track selection and original Atmos/surround preservation are not added.

## Privacy, ownership and progress

All manifest/segment/cancel requests use existing authenticated loopback `local:play` authority, exact source asset/stream identities and Host/Origin controls. No credential is put in a URL. The client checks the exact destination before adding its bearer header. Source paths remain private; no public file server, directory grant, remote stream or new listening port is introduced. The existing source/device identity and media-element full timeline continue to drive immutable playback observations.

One processing lock is shared by full fallback and section conversion. Each section has a 25-second conversion budget, 16-MiB output limit and validation before atomic publication. The marked disposable cache is bounded by 8 GiB/128 generated files and 128 active profiles; only recognized generated files are cleaned. Original size is bounded by 8 GiB and known duration by 24 hours. Unknown ownership, changed source, invalid indices, bad fragments or lack of space fail safely. Preexisting partial content is not overwritten by a request. Cancellation sets the issued stream's stop flag and waits for owned conversion; it remains possible after the original disappears. Application identity, schema, secret storage and event policy are unchanged.

The HLS controller is attached only after owned startup creates its session and initial bookmark. Late/cancelled allocations are settled and cancelled before close acknowledgement; failed cleanup remains retryable. A saved offset is still restored and verified before observations, and destroying the streaming source revokes metadata-restored readiness. No zero bookmark is emitted to hide an initialization/seek error. One native volume control remains.

## Measured result and evidence

The synthetic browser evidence is linked below. The generated comparison fixture is 300 seconds, 160x90 H.264/E-AC-3, 7,390,464 bytes; it is not a representative high-complexity 1080p movie or a claim about physical speakers. Timings begin at Play here or the explicit seek/reopen, excluding fixture generation and application boot. They are local observations, not stable CI latency thresholds or universal instant-play guarantees.

Latest [raw timing evidence](../testing/performance/2026-11-26-fast-playback.json): poll-confirmed playable readiness 2017.103 ms, far seek to 240 seconds 2950.117 ms, and reopen at the saved position 1963.046 ms. The browser requested sections 0, 1, 39, 40, 41, 40 and 41; it made zero complete-file preparation requests and did not encode the intervening movie. Repeated section 40 uses the current profile's cache where applicable. Decoded nonzero audio and original-path bookmark identity pass. The older 23.948-second baseline measures complete conversion, whereas the new measurement includes click-to-frame work; it is not a paired p95 comparison. An earlier successful run measured 2054.621/1924.360/937.582 ms; both runs are retained rather than choosing the fastest. Poll confirmation can overestimate decode readiness; no frame-level timestamp or p95 claim is made.

PASS: 558 backend source cases (35.93 seconds), excluding native-owner and fresh installer/frozen checks. Sixteen new segment contract/API cases cover no work at manifest time, far-seek-only generation/cache reuse, source/stream binding, index bounds, malformed output, preserved existing partials/unknown ownership, cancellation including missing originals, shared-budget/cleanup-lock failure handling, and scoped authenticated reads with no fabricated history. Existing event, replay, migration, recovery, catalog and codec regressions remain green. Ruff and formatting pass across 92 Python sources including developer probes.

PASS: 78 frontend unit cases across 15 files, strict TypeScript, and all eleven browser scenarios (reported 1.2 minutes). Unit coverage includes exact URL/header restrictions, capability/direct fallback, cancellation retry, invalid IDs and settling late streaming allocations before close. Browser evidence adds the generated five-minute startup/seek/reopen/audio/bookmark case while preserving existing player lifetime, folder/library, accessibility and service restart scenarios.

## Dependencies and distribution

One frontend runtime dependency: hls.js 1.7.4, Apache-2.0, no runtime npm dependencies. Its package archive was verified against the registry SHA-512 and its exact version/integrity recorded in the lockfile. The normal `npm install` attempt was blocked by an existing locked `@jridgewell/trace-mapping@^0.3.34` resolution unavailable from the current registry. The verified hls.js archive was installed without re-resolving unrelated locked packages. Existing dependency resolutions are preserved; clean registry reinstall/remote CI remains an open gate rather than a claimed success. Provided notices and the full Apache-2.0 license are bundled in `licenses/`.

Distribution remains one `dist/MediaMark-Setup.exe` and the same Start-menu application/data/vault identity. No user's database, media, VLC preferences or running installation was used by tests or modified. No commit or push is performed.

Final v0.3.6 artifact: 23,836,098 bytes; SHA-256 `e48507b88f1144eb09208166670cb4269e70ff765f72f0fae314f910e086e068`. Locked Tauri/NSIS packaging and strict TypeScript/Vite build pass. Seven fresh final installer/frozen-sidecar cases pass in 20.27 seconds, including relocated bundled Python, license payloads, generated-media manifest/segment/cancellation and the existing complete-file fallback. Together with the source suite, 565 backend cases pass. Payload extraction and frozen execution do not prove an installed upgrade or clean-machine launch.

The lazy hls.js chunk is 578.15 kB (180.39 kB gzip); Vite's existing large-chunk warning remains visible. The core chunk is 298.67 kB (92.07 kB gzip). Rust unit/clippy, native-owner, installer wizard, installed WebView2/speakers, clean-machine and remote CI checks were not run for this slice.

## Remaining acceptance

Actual installed WebView2/MSE/native audio and the user's affected file need user acceptance. Files outside the supported compatibility case still depend on WebView2 codecs or the VLC fallback. Conversion throughput varies with resolution/complexity/CPU and large seeks can still buffer for a section. Native AT/upgrade/clean-machine/remote-CI, cold history and immediate post-kill native restart gates remain separate. This fix reprioritizes B-052 ahead of the next form-accessibility slice.
