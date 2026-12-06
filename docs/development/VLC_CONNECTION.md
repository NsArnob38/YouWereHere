# Connect VLC to MediaMark

Updated 2026-10-29. Remembered automatic tracking is implemented for VLC 3.0.23/API 3. Complete the following setup once; future normal VLC launches need no command flags or repeated password entry. Tracking runs while MediaMark is open. See [implementation and validation](../planning/B042_AUTOMATIC_VLC_REPORT.md).

The user has confirmed automatic tracking works. Use the single [MediaMark installer](INSTALLATION.md), then **MediaMark** from Start. It keeps the same saved library and connection. If setup already works, close only the older MediaMark, install and launch. Skip password/setup steps; VLC can remain open. Named portable previews are no longer the user distribution.

## Track through the desktop app

1. Fully close VLC once before setup. If you already saved its HTTP password in VLC Preferences, reuse that password. Otherwise open **Tools > Preferences > Show settings: All > Interface > Main interfaces > Lua**, set **Lua HTTP password**, save and fully exit VLC. Keep this password local.
2. Close the older MediaMark, run setup once and then open **MediaMark** from Start:

```powershell
& 'J:\Continuum\dist\MediaMark-Setup.exe'
```

3. Choose **Connections**, leave **Remember and reconnect automatically** checked, enter that existing password and select **Set up automatic tracking**. Review the setup explanation there: it enables HTTP for normal VLC launches, binds it to **127.0.0.1**, preserves other interfaces and the existing VLC password, and saves MediaMark's credential in **Windows Credential Manager**. The field clears immediately. A running VLC or mismatched password produces an actionable message instead of changing its setup.
4. Open VLC normally from its shortcut or by double-clicking a local media file. MediaMark changes from **waiting** to **connected · playing**. Choose **Home**: the filename, saved position and **File details** (filename, folder, full path) update. **Unmatched** means the catalog identity has not been confirmed; tracking still works. Existing generic entries gain details when that file is observed again; older unobserved files need playing again or manual title editing.
5. Close/reopen VLC: MediaMark waits and reconnects. Close/reopen MediaMark: remembered opt-in reconnects without the password form. Collection is inactive while MediaMark is closed and does not reconstruct that missing interval.
6. **Pause automatic tracking** stops collection across app restarts; **Enable automatic tracking** uses the saved credential without asking again. **Forget saved connection** stops collection and removes MediaMark's vault entry. Neither removes saved history or changes VLC's own password/interface preferences. To turn off VLC's HTTP interface too, disable **Web** under VLC's **Main interfaces** preferences and restart VLC.

No password is stored in MediaMark JSON/SQLite/events/logs or returned by its API. VLC still owns its already-saved password in its own preferences. Paths/history are private local metadata; they are not transmitted externally. Setup supports the standard Windows VLC profile; portable/custom `--config` profiles and parallel independently listening instances need separate configuration. No other media player or Spotify support is claimed.

No automatic completion is inferred from a stopped player. If connection fails, fixed diagnostics identify auth, loopback, ownership, version or storage problems. Do not share raw responses or secret-containing config files. Tracking evidence: [B-041 report](../planning/B041_VLC_ADAPTER_REPORT.md).

## Resume a saved file (v0.1.1)

1. Close MediaMark and install the updated `dist/MediaMark-Setup.exe`, then open MediaMark from Start. Existing history and remembered VLC setup remain in the same location.
2. Leave VLC tracking enabled. In **Home**, **Saved progress** or **History**, choose **Resume in VLC** on a local item with a saved path/position. This deliberately opens/replaces the current VLC item if needed.
3. MediaMark checks the file, pauses briefly, seeks to the saved position, verifies the observed offset within two seconds, then resumes and observes playback. The result reports the verified position. A guessed command acknowledgement alone is not success.
4. With enabled remembered setup, Resume can launch a closed standard-installed VLC using its existing profile. Session-only/custom-install users should open VLC first. Closing MediaMark stops collection and does not close a player launched by this user action.

Missing/moved/unreadable files and disabled connections produce guidance. Unknown paths/positions offer no button. If verification fails, VLC may already have opened/paused the file: check it before retrying. Pause/Forget/shutdown cancel further commands. No directory scanning, implicit collector opt-in or automatic completion is added. See [resume evidence](../planning/B042_RESUME_REPORT.md). Real generated-audio tests pass; the user's installed/native and full video seek matrix remain separate checks.

## Optional developer probe / session-only troubleshooting

The commands below are optional diagnostics, not the normal launch procedure after automatic setup. For a connection that should not be remembered, uncheck **Remember and reconnect automatically** and use **Connect VLC** with an already configured loopback interface. This pauses remembered auto-start intent and keeps the submitted password in memory; it does not replace an existing vault credential.

Historical foundation inspection on 2026-10-28 found VLC **3.0.23** under Program Files (x86). Subsequent user-run probes supplied the three basic states noted above. No password or private VLC configuration was read by the assistant.

## User setup

1. In VLC, open **Tools > Preferences**, select **All** settings, then **Interface > Main interfaces > Lua**. Set a dedicated password under **Lua HTTP**, save, and fully exit VLC. Keep this password local; do not paste it into chat, source, a URL or a command line.
2. Start VLC with its HTTP interface bound only to this computer. The flags below contain no password:

```powershell
& 'C:\Program Files (x86)\VideoLAN\VLC\vlc.exe' --extraintf=http --http-host=127.0.0.1 --http-port=8080
```

If VLC is installed elsewhere, use its actual executable path. Do not use wildcard addresses or change firewall settings to expose the interface. Close other VLC instances first so the chosen endpoint has one owner.

3. Open an owned/test local media file in that VLC instance. From the MediaMark repository root, run the developer probe and enter the password at its hidden local prompt:

```powershell
.\backend\.venv\Scripts\python.exe -m mediamark.connectors.vlc_probe --port 8080
```

The probe verifies Windows listener ownership and loopback binding before asking for a password. It makes bounded read-only requests for status and playlist, with no redirects or environment proxy use. It writes no database and prints only version/state and availability flags; names, paths, URIs, raw responses and authentication headers are omitted. Password stays in process memory and is not saved by MediaMark. This source-development tool uses locked dev `httpx`; it is not a packaged player connector or credential-vault workflow.

The resulting summary can be shared without the password or media paths. Repeat once while playing and once after pausing to establish the read contract. No playback command or seek is sent by this probe. If the probe fails, verify the port/listener/password locally; do not paste raw VLC responses or configuration files containing private data.

## Gate before automatic tracking

B-040 has user-run basic state/identity evidence. B-042a has real isolated Windows vault and VLC normal-launch/restart evidence using generated audio and separate preferences. The user's packaged setup and real dashboard file rendering still need confirmation. Real EOF/control/seek accuracy remain open. B-042 user-requested open/resume and observed seek verification remain separate. Spotify is deferred.

## Primary source checks

The pinned [VLC 3.0.23 request contract](https://raw.githubusercontent.com/videolan/vlc/3.0.23/share/lua/http/requests/README.txt) describes status/playlist and seek/input commands. The [Lua HTTP implementation](https://raw.githubusercontent.com/videolan/vlc/3.0.23/share/lua/intf/http.lua) requires a password and directs host binding through `--http-host`; [module settings](https://raw.githubusercontent.com/videolan/vlc/3.0.23/modules/lua/vlc.c) define Lua HTTP password configuration. These are source-level checks; successful live observations and controls are separate gates.

## MediaMark player handoff (v0.2.0)

Import files in Library and choose Play here or Open in VLC. Save & continue in VLC pauses/saves the in-app player before VLC resumes. Exact normalized local paths on the same device share progress; renamed/copied files are separate identities. Pause one player before continuing in the other. Native activation and paused-to-playing VLC activation create new observation epochs; latest activation owns the bookmark. Keep MediaMark open for collection. Unsupported in-app codecs can use VLC without losing the saved offset.

## In-app audio compatibility

VLC also supplies a private offline conversion process for H.264 MKV with E-AC-3/AC-3/DTS when Play here is selected. It uses an isolated configuration and no HTTP listener or remembered credential. It does not control your existing VLC window or generate observed playback. AAC stereo output is disposable; events/bookmarks and Open in VLC continue to refer to the original file. See ADR-020 and the installation guide for limits.

## v0.3.6 in-app startup

For supported H.264 MKVs with E-AC-3/AC-3/DTS audio, MediaMark can prepare short compatibility sections on demand rather than waiting for a whole-file copy. It uses an isolated installed VLC converter, without changing preferences or requiring a VLC HTTP tracking connection. Normal VLC tracking/resume setup above is separate. Compatible files keep their direct path; MSE-unavailable runtimes retain complete-file preparation. Original files/bookmarks are preserved; the temporary H.264/stereo-AAC rendition can differ in quality. See [startup measurements and native acceptance limits](../planning/B052_FAST_PLAYBACK_REPORT.md).
