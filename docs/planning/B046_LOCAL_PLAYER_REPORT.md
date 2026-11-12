# B-046: Local imports, in-app playback and shared VLC progress

2026-10-30, v0.2.0. User-requested addition under [ADR-018](../decisions/ADR-018-local-import-and-playback.md).

## Delivered behavior

- Library: select local movie/episode files, review/edit titles and ordered episode numbering, choose/create a series, atomically import references and list saved positions with bounded pagination/polling.
- Native player: restricted per-file asset protocol, actual HTML media controls, saved-offset restore, observed play/pause/seek/rate samples, bounded retry queue, save/close and save/continue in VLC. No fake completion or progress percentage.
- Shared exact-file playable/device identity for VLC and MediaMark; separate immutable evidence, one selected bookmark. Latest activation wins under existing policy. Manual/confirmed identities remain protected.
- Strict scoped local API; validated regular local files; native picker; no media upload, scan, copy, external requests or database schema change.

## Validation

Passed before packaging: 404 backend tests (native-owner smoke explicitly excluded to avoid activating a user's running app), 49 frontend unit tests, three browser scenarios, two Rust media-boundary tests and ten Rust lifecycle tests. The extended isolated real-VLC 3.0.23 test passes, including pause/activation and cross-provider bookmark handoff. Ruff/format (76 files), TypeScript/Vite, rustfmt, Clippy with warnings denied, 261 artifact checks/216 local links and Git whitespace checks pass. The browser screenshot `runtime/evidence/local-player.png` was visually inspected: player, import section, saved offset and responsive media shell render; generated WAV has no video artwork. Browser evidence uses a generated WAV, the real authenticated API/SQLite and actual HTML decoding; only picker/asset serving are test adapters. The real VLC test uses its own generated media/profile/HTTP port/database, covers import identity and native-sample/VLC bookmark handoff, and never touches the user's setup. These complementary tests do not prove native WebView2 playback.

## User acceptance still required

Close MediaMark and install the same `dist/MediaMark-Setup.exe`. Open Library -> Add local files -> review Movies or TV/show episodes -> Add selected files -> Play here. Seek, pause and Save & close; reopen and verify the saved offset. With existing VLC opt-in active, choose Open in VLC or Save & continue in VLC, then verify the bookmark after VLC playback. Pause one player before continuing in the other.

Native file-dialog parenting, native asset playback/audio, representative user codecs/subtitles, wizard/installed upgrade and clean-VM acceptance remain open. WebView2 codec support is limited; use VLC for unsupported files. References become unavailable if originals move. No whole-folder scan, automatic metadata/posters, universal codec engine or simultaneous-player synchronization is included.

## Packaged verification

The final locked v0.2.0 release/NSIS build succeeded. The same `dist/MediaMark-Setup.exe` is 23,589,547 bytes; SHA-256 `92ce9f6affec32a2cfc38d69e7bb0164ffcc9157f2966ca5a75c317588bf9dba`. Read-only installer extraction/payload identity and relocated frozen-runtime test passed, now exercising import, private file resolution, native-source observation, close and saved-position reads without system Python. Six fresh frozen lifecycle/API tests also passed. The final three browser tests include a decode-error/reset regression that preserves the bookmark. The 49 frontend tests and strict TypeScript build passed again after that fix.

This did not execute the installer wizard or replace a running installed application. Native-owner activation smoke was excluded during the user's live session; native visual/video/codec, installed upgrade, clean-VM, signing and remote-CI gates remain open. No user files/settings were inspected and no commit/push was made.
