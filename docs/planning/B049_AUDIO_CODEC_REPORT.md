# B-049: Diagnose and repair silent E-AC-3 playback

2026-10-30, v0.2.3. [ADR-020](../decisions/ADR-020-local-audio-compatibility.md) / FR-023.

## Actual-file investigation

The user supplied an affected MKV. Read-only bounded track metadata identified `A_EAC3` and `V_MPEG4/ISO/AVC`, duration 1660.224 seconds. No user database/history/vault was inspected. The browser decode probe at source position 60 seconds yielded zero decoded PCM for the original. An audio-compatible MP4 made with installed VLC yielded nonzero PCM (peak approximately 0.0179 at test volume 10%), duration 1660.224375 seconds and 1920x1080 video. The original was not modified. A short sample and full-copy probe were private ignored development artifacts, never test fixtures or committed assets.

This supplies a concrete codec/container failure reproduction and successful compatible decode; volume UI alone was not a fix. It remains distinct from the user's installed WebView2/audio-device acceptance.

## Implementation

- Automatic local preparation on Play here for H.264 MKV containing E-AC-3/AC-3/DTS: video without re-encoding, stereo AAC in a temporary MP4.
- Independent bounded metadata/converter module, strict imported-asset API, atomic output publication, duration/source validation, cancellation/shutdown and private generated cache. No event/schema/policy changes.
- Original file remains the shared playback/VLC identity. Preparing a copy emits no zero bookmark; progress starts only from actual playback observations. Missing converter/cache/disk errors preserve existing progress and offer explicit VLC handoff.
- One native volume control; removed the duplicate app slider/buttons. Optional sound test is collapsed into troubleshooting.

First playback can take a few minutes and needs enough free space for a temporary video-sized copy. Repeat playback reuses it during the current app session. The copy has stereo audio; use the unchanged original in VLC for surround/Atmos and subtitles. This bounded path does not cover every container/video codec.

## Validation

Final counts/package evidence follow after execution. Tests use generated fixtures, never the user's file. The actual-file investigation above was separate, explicitly user-authorized local diagnosis. Native installed sound/output, update wizard and clean-VM gates remain open until the user checks the rebuilt app.

## Video-copy limit

The full-file elementary-stream check found different packetization and one fewer coded-picture NAL in the VLC-created copy (41,504 vs 41,505 original). A forced alternate demux did not remove this final-frame discrepancy. Video is copied rather than re-encoded, but bit-exact/gapless final-frame preservation is not claimed; this approximately 40-ms tail limit stays open for playback-engine hardening. The original remains untouched and the output container duration matches within 0.000375 seconds. Native/audio-device acceptance and broader codec/video matrix remain open.

## Executed validation

PASS: 411 backend tests excluding native-owner activation and installer payload, then the installer payload test separately (412 total distinct backend cases); six fresh frozen lifecycle/API tests also rerun. The payload test now performs actual generated E-AC-3 conversion in the extracted frozen runtime without system Python, verifies AAC/H.264 metadata and shutdown cache cleanup, and confirms the dev FFmpeg executable is absent from distribution. Native-owner activation stays excluded while the user's app may be running.

PASS: 58 frontend unit tests, five real-API browser scenarios (including generated H.264/E-AC-3 -> AAC, measured nonzero audio and original-file progress identity), 14 Rust boundary/lifecycle tests, strict TypeScript/Vite, Ruff/format (80 Python files), rustfmt, Clippy with warnings denied, locked dependency checks and 277 design checks/232 local links. The synthetic codec screenshot was visually inspected and shows only native volume controls with collapsed troubleshooting. A stricter per-track duration check was retained after fixing the synthetic fixture's timestamps.

Private developer diagnostic video copies and source-path scripts were removed after verification. Original user media remains unchanged. No user database/vault/configuration was inspected or changed. No commit/push, installed replacement or clean-VM success is claimed.

## Final artifact

Final strict-duration locked v0.2.3 release and NSIS build passed. The same `dist/MediaMark-Setup.exe` is 23,634,683 bytes; SHA-256 `db9144071ca98d460d63a177709991b9b6efcd7269e6a0ff0fd96b647f2380d6`. The updated read-only installer/frozen conversion test passed again against this exact build. It verifies that only the runtime VLC converter is needed, development FFmpeg is not bundled, and generated outputs are removed on shutdown. The user's running installation was not overwritten.
