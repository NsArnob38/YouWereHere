# ADR-029: Test native playback for local MKV files

2026-12-04. Prototype decision for the reported seek stalls, sound gaps and blockiness.

## Motivation

ADR-026 and ADR-027 convert the picture and audio on demand for the browser player. The affected episode showed missing AAC coverage around section boundaries and conversion throughput below 2× playback demand. Copying video and converting only audio preserved the picture when tested separately, but preparing a complete episode still took about 52 seconds. The requested alternative is to decode the original local file as playback happens.

## Prototype and candidate integration

The Windows-only development probe opens one explicitly selected regular local file via libVLC in a dedicated HWND and feeds verified timestamps into MediaMark's existing local observation service. It uses a temporary SQLite root and reopens it before restoring the position in a fresh player. It launches no VLC application and sets no VLC preferences. No transcoding, content copy, new runtime dependency or installer change is involved in this slice.

The tested 64-bit runtime was VideoLAN's portable 3.0.23 archive with its published SHA-256 verified. The user's 32-bit VLC remains separate. The prototype uses a small Tk host for native video. Integration into MediaMark's Tauri shell must prove native child-window sizing, layering, focus, controls and release order. Keep original asset identity and scope native commands to exact imported assets and owned playback lifetimes. Confirm runtime discovery and review distribution terms before selecting a packaging approach. The prototype does not change the production playback engine.

Implementation references: [VideoLAN portable runtime](https://download.videolan.org/pub/videolan/vlc/3.0.23/win64/), [Windows HWND contract](https://raw.githubusercontent.com/videolan/vlc/3.0.23/include/vlc/libvlc_media_player.h), [playback counters](https://raw.githubusercontent.com/videolan/vlc/3.0.23/include/vlc/libvlc_media.h).

Run on Windows from the repository using a trusted unpacked x64 runtime and an explicitly selected H.264/AAC or H.264/E-AC-3 test clip of at least one minute.

```powershell
.\backend\.venv\Scripts\python.exe scripts/probe_libvlc.py --vlc-dir <trusted-runtime-dir> --media <local-test-file>
```
