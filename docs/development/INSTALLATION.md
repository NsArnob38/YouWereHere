# Install and open MediaMark

One user-facing file: `dist/MediaMark-Setup.exe`.

1. Close the currently running MediaMark. VLC can remain open.
2. Run `J:\Continuum\dist\MediaMark-Setup.exe` and complete installation.
3. Open **MediaMark** from Windows Start. Use this same app from now on.

Existing library, progress and VLC opt-in use the same application data directory and vault entry. Do not repeat VLC setup if it already works. App/backend/runtime files install together in the current user's local application directory; you do not manage them separately. This is a single-file **installer**, not a standalone portable EXE.

Updates use the same installer/installation with increasing release versions. Close MediaMark before updating. Old `runtime/portable` previews are development artifacts; stop using those shortcuts. They are not deleted while a copy may be running.

## YouTube preview

MediaMark includes **MediaMark for YouTube** in the `youtube-extension` folder next to the installed executable. MediaMark uses that installed folder to identify the bundled extension automatically.

1. Open `chrome://extensions`. If the installed extension is already loaded, press **Reload** on its card. Otherwise enable **Developer mode**, select **Load unpacked**, and choose the installed app’s `youtube-extension` folder. Refresh any YouTube tabs that were already open.
2. On first setup, open the MediaMark extension popup, select **Enable automatic tracking** and grant Chrome access to YouTube and the local MediaMark service.
3. Open MediaMark. The popup shows **Connected to MediaMark** when the desktop is ready. Chrome remembers the grant and the tracking setting in your profile, including after browser restarts. Grant permission again only if Chrome no longer has it.

With both apps open, watch a regular YouTube video. MediaMark saves the position when you pause or seek and periodically while you watch. **Resume on YouTube** in **History** or **Saved progress** opens the saved video in your default browser at the bookmarked second. Existing bookmarks also get thumbnails when their cards are visible. MediaMark fetches available images from YouTube and stores them in a local cache for offline viewing. [Thumbnail design](../decisions/ADR-034-youtube-thumbnails.md)

Use **Pause automatic tracking** in Chrome to pause observation. **Disconnect YouTube extension** in MediaMark revokes access across restarts. **Allow Chrome connection** restores it. If you loaded the extension from a different folder, use **Connect another unpacked copy** in MediaMark. [YouTube setup design](../decisions/ADR-033-bundled-chrome-connection.md)

This local build requires the existing WebView2 Runtime and does not download it during installation. Payload/runtime tests pass; actual wizard/repair/installed-window, signing and clean-machine tests remain open. Nothing was installed automatically over the user's running app.

## Developer packaging

```powershell
powershell.exe -NoProfile -File scripts/Package-Desktop.ps1
```

This uses project-local Rust, freezes Python, builds React/Tauri/NSIS and stages the verified file at the same output. Build dependencies may need internet; tracking remains local. `-SkipBuild` only stages an existing installer and does not prove freshness.

## Native playback

The fullscreen controls hide after about three seconds of inactivity during playback. Move the mouse or press Tab to bring the controls back. The dock stays open while paused or when you use its controls. Press Escape to return to the regular player.

The installer includes the x64 libVLC runtime, its playback plug-ins and VideoLAN notices. An existing 32-bit VLC installation can still be used for external playback and tracking. MediaMark prefers its bundled engine for the in-app player. **Native playback · Original video** confirms that the renderer is opening the original. **Exit fullscreen** returns to the regular player.

The build stages a pinned VideoLAN archive via `scripts/Stage-LibVlc.ps1`. It verifies SHA-256 before extracting the selected runtime files. The archive and matching source are available from [VideoLAN's v3.0.23 release directory](https://download.videolan.org/pub/videolan/vlc/3.0.23/).

Read-only payload check with 7-Zip on PATH:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/integration/test_installer_payload.py -q
```

It extracts into a temporary root and runs only the frozen backend with synthetic history/isolated data, not the installer. It skips explicitly without Windows/7-Zip/the installer. Portable staging remains for development/native tests only. See [ADR-016](../decisions/ADR-016-single-windows-installer.md).

## Local movies and shows (v0.2.0)

Open Library -> Add local files. Review file titles; choose Movies or TV/show episodes. For episodes select/create a series, season and starting episode, and review order. Add selected files, open its title card, then Play here. MediaMark references the originals; moving them breaks access. Save & close preserves the current position. Save & continue in VLC saves first and uses existing VLC setup. Both players share the exact file's bookmark; pause one before using the other. WebView2 format support varies, so use VLC if a file cannot play here. Native playback/codec acceptance remains a separate user check.

## Add a folder and clean episode names

Library -> Add folder includes supported files in subfolders. Review the suggestions: `Show S01E02 1080p...` becomes `Show ? S01E02`, under season 1/episode 2. Edit incorrect fields before Add selected files. Other names are flagged for review; manual numbering is still available. This changes library labels only, never original filenames. Up to 1,000 files per selected folder are reviewed; limit/skipped-entry notices are explicit. Large imports commit bounded chunks and retain unadded rows after failure. Existing confirmed labels are kept.

## Diagnose missing sound (v0.2.2)

Use the built-in video speaker/volume control. Open Sound troubleshooting for Test sound, a short synthetic tone independent of the file. If nothing is heard, check Windows Settings -> System -> Sound -> Volume mixer for MediaMark's mute/volume/output device. If the tone is audible but the file remains silent, continue with Save & continue in VLC and report that result: the file's audio format/container may not decode in WebView2. The patch does not add VLC codecs to the in-app engine. Sound-test output does not create media history.

## E-AC-3/AC-3/DTS compatibility (v0.2.3)

Update with the same installer, then Play here. H.264 MKV files with these audio formats prepare a temporary local MP4 with video without re-encoding and stereo AAC. Keep installed VLC available; no separate converter download is needed. First playback can take a few minutes and requires video-sized free space; prepared copies are reused during the app session and cleaned on close. Preparation has an 8-GiB cache/input limit and ten-minute timeout. Closing MediaMark cancels it. Errors preserve the original bookmark and allow VLC handoff. Use the original in VLC for surround/Atmos/subtitles. The in-app player now has only its built-in volume control; sound diagnostics are collapsed below it.

## Title shelves and player tools (v0.3.0)

Close MediaMark normally, run the same `dist/MediaMark-Setup.exe`, then open MediaMark from Start. Imported shows appear once in Library; open a card and choose a season. Search and the All titles / TV & shows / Movies filter help find titles. Existing raw catalog/source matching is under Manage catalog and source matches. Files remain at their original locations.

The player adds back/forward 10 seconds, Speed, time remaining, manual Previous/Next episode and Picture in picture when supported. Switching saves the current bookmark first; retry a failed save before switching. Load subtitles accepts your local UTF-8 `.srt`/`.vtt` under 1 MiB for the current playback session; hide/show/remove controls appear after loading. Embedded MKV tracks are not exposed by this web player.

Focus the player region for Space/K play/pause, J/Left back, L/Right forward, M mute and F fullscreen. Fields/buttons keep their usual keyboard behavior. Volume stays in the native video controls; Sound troubleshooting is optional. Native caption rendering/PiP/audio and installed upgrade acceptance still need a user check. Covers remain decorative local artwork, with no online poster lookup.

## Player reliability update (v0.3.1)

Use the same installer after closing MediaMark. Closing a player while it is loading now waits for any issued startup to settle and cleans up before switching. Retry saving waits for the saved position to restore; an offset beyond the current file duration preserves your bookmark and offers VLC instead of restarting progress at zero. No VLC setup needs repeating.

## Audio preparation after restart (v0.3.2)

If the player reports Could not prepare this file after restarting MediaMark, install v0.3.2 with the same setup EXE after closing the app. This fixes MediaMark rejecting its own Windows audio-cache marker. Keep installed VLC available, then try Play here again. No cache deletion, reimport or VLC setup is required. Actual native audio remains a user check.

## Automatic player access for episode sites

Open the extension on an HTTPS episode page and select **Enable automatic player access**. Review the browser request for all HTTPS sites and local desktop access. This one-time setting applies to that browser profile. Select **Track this site** once for each site you want to track. Sites already enabled keep their setting. New visible embedded players can then save automatically. Refresh existing episode tabs after updating the extension.

Use **Stop tracking this site** to exclude one site. Use **Disable automatic player access** to remove broad access and return to individual player approvals. If the browser removes a site permission, re-enable that site. YouTube tracking has its own switch.
