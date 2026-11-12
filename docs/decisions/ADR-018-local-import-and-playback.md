# ADR-018: Explicit local imports and in-app playback

Date: 2026-10-30. Status: accepted for the user-requested scope extension.

## Context

The blueprint prioritizes tracking external players. The user now explicitly requests that MediaMark also play locally selected movies/shows and share progress with VLC. This adds a local player without enabling broad scanning, external metadata, Spotify or a new media server.

## Decision

Use a native Windows picker, an editable import review and the existing catalog/storage. Users select movie files or an ordered episode batch, choose/create a series and review season/episode numbering. Imports reference original files; they do not copy or modify them. Maximum batch size is 50, further bounded by the existing 16-KiB request limit. Existing confirmed/manual labels survive repeated imports. A duplicate episode conflict rolls back the whole batch.

Use WebView2's HTML media element, not an embedded VLC distribution. Codec/container support depends on the installed runtime/codecs; unsupported files retain the saved bookmark and can open in VLC. No universal MKV/HEVC, subtitles, alternate audio, playlists or casting support is claimed. Those require separate work.

Keep `local_media` as an independent application service/repository/API. It converts bounded, sequenced observations into the existing immutable v1 intake contract. The domain reducer and schema remain unchanged. Import alone creates no playback event. Actual media events determine position/rate/duration and observed playing time. Startup, stop, error and EOF never imply completion. Samples and closing evidence retain IDs/body on uncertain acknowledgements.

Match native/VLC assets only by the existing normalized absolute Windows file-path hash on the same local device. Reuse the playable; retain independent source assets/sessions and manual mappings. This is path identity, not content identification: renaming/copying a file does not automatically merge it. Existing inconsistent/manual identities are preserved or rejected, not silently repaired. Shared progress uses unchanged policy-v1 session ordering: the latest player activation starts a fresh epoch. Pause one player before continuing in the other; concurrent playback does not mirror positions. Save/pause/close the native actor before explicit VLC handoff.

Only authenticated local reads/writes are allowed. Rust resolves an imported asset ID through the private API, validates the file and grants the asset protocol that exact file. No directory wildcard, arbitrary-path playback IPC, bearer query string, external stream or unauthenticated HTTP file server is introduced. Original paths stay in private local source metadata, outside raw events/logs. Reject network/reparse/nonregular paths. Asset grants last for the app process; close the app to clear them.

No migration is required: existing source assets, catalog hierarchy, sessions and projections support the new provider. Stable installation/data/vault identity remains unchanged. Release via the same single installer.

## Validation and remaining gates

See [implementation evidence](../planning/B046_LOCAL_PLAYER_REPORT.md). Real HTML decoding and isolated real VLC control are distinct from native WebView2/asset-protocol visual acceptance. Keep native picker/video/audio, representative codec files, installed upgrade and clean-VM gates open until actually exercised. No user database, credentials, preferences or real media are used by automated tests.

## 2026-10-30 audio incident

The user reports silence in MediaMark while the same file has sound in VLC; the codec is unknown. No forced mute exists in the shipped app source. Prior automated media evidence used zero-filled WAV and forced muted playback, so it did not establish sound output. Replace that fixture with a generated nonzero tone, verify decoded PCM through an analyser, and test mute/volume controls. Expose synchronized native/custom volume and explicit Unmute plus a short user-triggered Web Audio sound test. The test never changes the source/session/bookmark or Windows mixer. Nonzero browser PCM is not proof of physical speakers, native WebView2 output or this user's codec. Keep the incident open pending the user's sound-test/native result. Do not claim an audio codec compatibility fix from UI controls. No new decoding engine or conversion is introduced by this diagnostic patch. See [audio report](../planning/B048_AUDIO_REPORT.md).
