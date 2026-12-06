# ADR-027: Short compatibility sections and abandoned seeks

Date: 2026-11-26. B-052a, user-reported buffering when skipping ahead. Extends ADR-026 without changing event/schema/source identity or the direct playback path.

## Decision and evidence

Reduce on-demand compatibility sections from six to two seconds. An isolated generated 30-second 1920x1080/25-fps testsrc2 H.264/E-AC-3 fixture measured six-second conversion at 2.019/2.009 seconds and two-second conversion at 1.247/1.065 seconds, in that order. This is a small local converter experiment, not a p95 or representative movie benchmark. Shorter sections reduce the work blocking an uncached seek, at the cost of more owned VLC process launches and a larger manifest (at most 43,200 sections for the existing 24-hour limit). Existing byte/time/cache/profile bounds remain unchanged.

Monitor an authenticated segment request for HTTP disconnect while its work executes outside the event loop. Combine a request-local cancellation signal with stream cancellation; abandon queued work promptly and stop owned conversion when a seek supersedes its fetch. Recheck cancellation before atomic publication. Request cancellation must not close the stream, modify history or invalidate other requests. Failed/cancelled partial output is removed; the same stream can request its latest target. Preserve stable API errors outside task-group exception wrapping. Stream close/shutdown and original-file disappearance retain ADR-026 semantics.

The sustained test exposed clock gaps accumulating across independent muxes, beyond the initial short-seek test. Normalize owned TS PES PTS/DTS and PCR onto one source-time clock, including 33-bit wraparound, and omit per-section HLS discontinuities. Decode 0.5 seconds of preroll at nonzero destinations and 0.4 seconds of tail to flush encoders/muxing, then trim both tracks to the requested interval by complete PES. Use all-intra ultrafast H.264 so the retained first frame is independently decodable. Preroll moves recurring AAC encoder priming outside the retained interval. This adds temporary work/bitrate and may reduce quality at the existing bitrate; originals remain unchanged. Normalization only accepts bounded app-generated AVC/AAC output, never original media. Initial codec priming/frame quantization remains a decoder-level limit, not a claim of sample-exact native timing.

Do not lower output validation or fabricate seek completion. The player still observes actual media state and full original timeline. Keep direct playback and MSE-unavailable fallback unchanged. There is no whole-file background conversion, external dependency, player preference change, schema migration or arbitrary player control.

## Acceptance

Contract/API coverage must prove active and queued request cancellation, no late publication, shared-worker release, same-stream continuation and stable auth/error handling. Generated-media browser checks must cover sustained playback across short sections, cold far seek, repeated scrubbing, decoded audio after seeking, original-path bookmark persistence and reopen. Native/user-file/speaker and higher-complexity performance remain separate. See [B-052a evidence](../planning/B052A_SEEK_BUFFERING_REPORT.md).

Primary implementation reference: [VLC 3.0.23 TS muxer and timestamp offset handling](https://raw.githubusercontent.com/videolan/vlc/3.0.23/modules/mux/mpeg/ts.c). Local bundled hls.js source was inspected for continuity/remux behavior. The earlier ADR-026 per-section discontinuity decision is superseded by the continuous normalized clock.
