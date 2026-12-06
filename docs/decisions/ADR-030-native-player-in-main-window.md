# ADR-030: Embed libVLC in the MediaMark window

2026-12-04. Implements the native playback path proposed by ADR-029 in the Windows source build.

The Rust shell owns one libVLC 3 player and one child HWND in the main window. The React player positions and clips the native surface as the page scrolls or the window resizes. Native video opens the original imported asset through a scoped, authenticated loopback lookup. The renderer supplies an asset ID and an owned player ID. It cannot supply a file path, DLL location, command line, or external address through IPC.

The native controls cover play/pause, timeline seeking, ten-second jumps, speed, volume and fullscreen. Native observations use the existing event publisher. Startup restores the authoritative bookmark before publishing. Save, player handoff, and episode switching drain pending evidence before releasing the native player. Scope keyboard shortcuts to the focused player. The compatibility player remains the fallback when libVLC is unavailable and can be selected explicitly while a native player is open. The compatibility player retains picture in picture and external subtitle loading.

Fullscreen keeps the same owned decoder and gives its child surface the full viewport. A centered playback dock uses a temporary rounded cutout in the native window region while visible. The radius comes from the dock's computed CSS and is converted to device pixels with the bounds so the video remains visible outside the curved edges. Hiding the dock restores the region without resizing the picture. The dock idles out while playing and stays visible while paused, hovered or keyboard-focused. An owned fullscreen command reports cursor movement only as a boolean, only while MediaMark is in the foreground. Escape exits fullscreen. Closing the native player restores the window from fullscreen.

The shell accepts a standard x64 VLC 3.0 installation. The debug build also supports `MEDIAMARK_LIBVLC_DIR` for an explicitly selected absolute developer runtime. The installed 32-bit VLC cannot load into the 64-bit MediaMark process. The isolated Windows verification used the checksum-verified VideoLAN x64 archive alongside the source build. Redistribution specifications and native AT and multi-monitor acceptance remain open. No installer was built.

<!-- Keep the actual private input and any rendered frames out of the repository. -->

The first integrated test examined the native child pixels in the Tauri window and observed the same shell controlling playback, through the embedded engine. See [project progress](../planning/PHASE_2_PROGRESS.md).

The v0.4.0 local installation bundles the pinned, verified VideoLAN x64 runtime in `libvlc/`. MediaMark opens its packaged libraries from the application resource directory. Debug builds retain their explicit developer override. The staged package includes the original notices and omits the separate VLC application. The update preserves the installation and data identity under ADR-016. See [installation notes](../development/INSTALLATION.md).
