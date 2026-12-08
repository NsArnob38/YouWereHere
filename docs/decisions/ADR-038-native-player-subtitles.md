# ADR-038 Subtitle files in the native player

Accepted 2026-12-08 for FR-025.

Expose Add subtitles and a track selector in the native player dock, including fullscreen. The picker opens a single local UTF-8 SRT or VTT file up to 1 MiB. The native command checks the file and player identity, passes a local file URI to the current libVLC instance and lists the subtitle tracks it exposes. The user can switch between available tracks or turn subtitles off. Cancelling the picker leaves the selection in place.

The file may be selected before playback or while it is playing or paused. Selections are scoped to the current player lifetime, with up to 16 added files. Subtitle selection requires no extra WebView permissions, backend calls, file copies or stored subtitle settings. The playback timeline, observation publisher and original media file are independent of subtitle changes. The compatibility player keeps its existing SRT/VTT controls.

The isolated libVLC regression uses generated video and text tracks to verify adding SRT before playback, adding VTT while paused, and switching tracks off and back on. The desktop component test covers the picker action, cancellation, track selection and preservation of the initial bookmark.

The native adapter uses the libVLC 3 add-slave and subtitle-track APIs. [VideoLAN media player API](https://videolan.videolan.me/vlc-3.0/group__libvlc__media__player.html) [VideoLAN subtitle controls](https://videolan.videolan.me/vlc-3.0/group__libvlc__video.html)
