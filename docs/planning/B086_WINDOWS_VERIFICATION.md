# B-086 Windows release verification

Started 2026-12-15 with the existing Windows 0.4.25 distribution. The tested `dist/MediaMark-Setup.exe` had SHA-256 `3e2d74b649b7682ff383fbb94c4747d1eeb5a87a825ec2d9eec563fa0af194f3`. The source test checkout was at `71348bf`. The installer was extracted for testing, and the existing distribution file was retained.

## Verified

| Check | Evidence |
|---|---|
| Installer payload and SQLite migration suite | 22 pytest cases passed. These checked the extracted installer resources, frozen sidecar, and guarded migrations and backups. |
| Fresh native launch from the extracted installer | The Windows executable created a new revision `0003` database in an isolated data root. The loopback service became healthy, rejected an anonymous progress request, and had no events, bookmarks or remembered connector registration. A normal MediaMark window close exited successfully and removed its sidecar process. WebView2 used a temporary profile. |
| Upgrade at native startup and abrupt restart | A synthetic bookmark created using the 0.4.14 source at `4995449` started at schema revision `0001`. The extracted 0.4.25 executable upgraded it to `0003`, and immediate relaunch after forced termination reached health in 3.40 seconds on this run. The recovered bookmark was 754,000 ms (12:34). Its pre-upgrade backup retained the same bookmark and the original revision. The test also verified single-instance behavior. |
| Native player and lifecycle | 18 Rust checks passed in the regular run. The isolated libVLC subtitle and track-switching test, ignored by default, passed when run explicitly. This exercised the staged runtime and synthetic media. |
| YouTube extension | Both Chromium fixture tests passed. They covered same-tab changes, scoped playback writes, and reconnecting after replacing a grant through test discovery. The Rust resume check verified the saved whole-second URL. |

## Remaining acceptance

1. Use a disposable Windows test environment to run the NSIS wizard on a fresh profile. Check the Start shortcut, clean install, and actual upgrade from 0.4.14 to 0.4.25 with synthetic history and the default app data location. The current test host had WebView2 and no Windows Sandbox or configured VM available.
2. On that installation, play a synthetic local clip, seek, switch subtitles, and confirm the saved position after closing and reopening MediaMark.
3. In a disposable Chrome profile, load the installed extension, approve tracking once, then restart Chrome and MediaMark. Verify the connection returns through actual Chrome native messaging, pause a regular YouTube video, and open its saved timestamp from History.

The isolated runs used temporary data and WebView2 roots. The working installation, browser profile and saved history were left alone. See the [installation guide](../development/INSTALLATION.md) and [scope decision](../decisions/ADR-045-windows-desktop-focus.md).
