# ADR-026: On-demand local compatibility playback

Date: 2026-11-26. User-requested playback latency fix, B-052. Extends ADR-020/022; raw events, source identity and policy-v1 are unchanged.

## Evidence and decision

The existing compatibility path waits for the entire H.264/E-AC-3 movie to become a verified MP4, then discards it on app shutdown. A generated five-minute fixture took 23.948 seconds to convert locally. This architecture delays first playback even though the user only needs the current part.

For supported H.264 MKV files with E-AC-3/AC-3/DTS and a known bounded duration, serve an authenticated, explicit in-app VOD rendition as six-second, on-demand H.264/AAC MPEG-TS segments. Re-encode video using the installed VLC x264 ultrafast/zerolatency preset so each requested segment is independently decodable after arbitrary seeks. This supersedes the video-copy-only constraint **for this fast path**; originals are preserved, while the compatibility rendition may have different video quality and stereo audio. Other files keep direct playback. MSE-unavailable runtimes retain the existing completed-MP4 fallback.

Bundle pinned `hls.js` locally to manage timeline, buffering, seeks and transmuxing; no CDN, remote media server or new listener. Its worker is disabled, so existing CSP needs no worker relaxation. Every request is restricted to the exact loopback asset/stream manifest or numbered segment path before sending a memory-only bearer header. URLs contain no credentials or private paths. POST begin is explicit `local:play`; all manifest/segment/close requests retain Host/Origin/auth and scoped asset checks. A stream UUID binds the validated source identity/size/mtime. Source change, bad IDs/indices or a closed stream fail safely.

Segments are generated only when requested, with one bounded conversion worker, owned temporary files, exact cache marker, atomic publication after validation, per-fragment size/time limits, total cache bounds and cancellation. Each segment is self-contained; manifest discontinuities make HLS map it to the original file's full timeline. Do not expose partial files, grant directories or infer playback from preparation. Pause/save/close lifetime semantics remain under ADR-022; destroy the HLS controller and acknowledge cancellation before handoff. Shutdown cancels processing and removes only recognized owned fragment files.

## Validation and limits

Use generated media and isolated roots. Measure cold playable startup, far seek/resume, decoded nonzero audio, cancellation and original-file/event identity. Native WebView2/hardware speakers and user-file acceptance remain separate. This is a bounded compatibility transport, not external streaming, universal codecs, automatic background scanning or completion inference. See [B-052 report](../planning/B052_FAST_PLAYBACK_REPORT.md).

Primary sources: [VLC 3.0.23 x264 options](https://raw.githubusercontent.com/videolan/vlc/3.0.23/modules/codec/x264.c), [VLC 3.0.23 muxers](https://raw.githubusercontent.com/videolan/vlc/3.0.23/modules/mux/mp4/mp4.c), [hls.js API](https://github.com/video-dev/hls.js/blob/master/docs/API.md), [Media Source Extensions Recommendation](https://www.w3.org/TR/2016/REC-media-source-20161117/).
