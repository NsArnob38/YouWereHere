# YouTube playback tracking

2026-12-07. Phase 6 planning for FR-015. The installed VLC workflow is user-verified, and Windows CI passed. The separate clean Windows offline test stays open while YouTube work proceeds. [Windows CI run](https://github.com/NsArnob38/YouWereHere/actions/runs/47690705791)

## First slice

Build an unpacked Manifest V3 extension for Chrome on Windows. Begin with one ordinary YouTube watch tab and a synthetic fixture. With tracking enabled explicitly, observe play, pause and seek on the active video element. Print only synthetic observation summaries in the fixture. A live probe should report event types and whether timing and identity are available, without logging titles or video IDs. Confirm that navigating to another video in the same tab starts a fresh observation epoch. [Chrome content scripts](https://developer.chrome.com/docs/extensions/develop/concepts/content-scripts)

Map observable media events to the existing v1 intake contract after validation. Use `playing` as evidence of playback and `seeked` as the new position. Buffering, unavailable duration, ambiguous video identity and uncertain ad state need explicit coverage. Start with periodic playing observations and test that reconnect and replay never add time across an unobserved gap. Treat ad classification as a live acceptance requirement because the DOM alone does not guarantee a reliable distinction. [HTML media element events](https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement)

## Pairing and storage

Keep the first probe independent of the production API. The existing service binds to an ephemeral IPv4 loopback port and restricts origins. Test one route for desktop discovery and an opt-in writer credential bound to the paired extension, device and YouTube source. Evaluate an extension service worker making exact loopback requests against a Windows native messaging host. The former requires verified permissions and safe endpoint discovery. The latter requires browser registration for the exact extension ID. Choose after testing reconnection on backend restart, permission denial and credential revocation. [Local API boundary](../architecture/API_SECURITY.md) · [Chrome extension requests](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests) · [Chrome native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)

Keep the desktop runtime token in the desktop. The browser page must never receive a writer credential or supply a request destination. Use a stable video identifier as the candidate source key and retain immutable event IDs and bodies on retries. Store progress through the existing local projection. Keep full page URLs, tracking query parameters, account information and browsing history out of events and diagnostics. Give each tab and navigation epoch independent session ownership.

## Acceptance

- **B-060a.** Synthetic watch-page observer, navigation boundary and a real Chrome watch-tab probe with no production writes.
- **B-060b.** Pair the exact extension on the installed desktop. Test rejected and revoked writers, paused tracking, browser worker restart and a changed backend port.
- **B-060c.** Watch a video, pause, restart MediaMark and see the saved position. Add explicit reopen at the saved position. Verify two tabs, page navigation, ads and Shorts separately before declaring FR-015 complete.

## B-060a developer probe

Run `node apps/browser-extension/build.mjs` from the repository after installing the locked desktop npm dependencies. In a test Chrome profile, load `apps/browser-extension/dist` as an unpacked extension in `chrome://extensions`. On a regular YouTube watch tab, open the extension action and choose **Start probe**. The tab’s DevTools console shows the event name, a page-scoped session number, and three availability flags. **Stop probe** removes the listeners. A full reload ends the probe. The manifest grants `activeTab` and `scripting`, so the extension activates on the selected tab through its action.

The selected watch ID must agree with the player’s watch container. During a live same-tab navigation, Chrome reused the video element and loaded new media metadata before YouTube updated its watch container. The probe now accepts a reused element only when the route and container agree and it has either received new metadata or observed a different source with metadata available. It keeps the source location in memory and omits it from diagnostics. The observer pauses while the player signals an ad. Those signals are specific to the observed YouTube page structure and may miss other variants.

The automated Chromium scenario uses a generated WAV and a test-only extension manifest to exercise the isolated observer. It covers explicit start and stop, unrelated media, play, pause, seek, buffering, an ad marker, unknown duration and same-tab identity changes.

A fresh Chrome profile using the regular extension confirmed play, pause and seek on a public watch page. The follow-up test activated the extension action and selected a second video in the same document. The probe closed the first epoch through the observed ad boundary and started a second epoch with timing available. This verifies that transition on the tested watch pages. The installed probe has no backend connection or persisted history.

## B-060b transport experiment

A disposable Chromium Manifest V3 worker used an IPv4 loopback host permission and sent a synthetic v1 YouTube snapshot and seek to the real MediaMark event intake. Only the test process allowed the exact extension origin and provisioned a random, YouTube-bound write credential. The test confirmed SQLite progress at 42 seconds, idempotent retry, and rejection of a page origin, unrecognized credential, mismatched source and history read. The publisher takes an already serialized body so retry callers can preserve the exact pending observation. It accepts a local port and sends only to the fixed playback-events path without following redirects.

The initial test used a disposable manifest and a fixture-only policy. The next slice replaces them with the desktop approval API and optional Chrome loopback permission. [Chrome extension requests](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests)

The ad regression also covers the period immediately after YouTube removes an ad marker. If the last known ad source still occupies the same video element, the observer waits for a different source with available metadata. This leaves same-source and unmarked ad variants open for live validation. TypeScript, Ruff and all 13 Chromium scenarios pass.

## B-060b session-only desktop pairing

Build the extension and load it unpacked as above. On `chrome://extensions`, copy the ID of the MediaMark extension. In a desktop build from this source, open **Connections → YouTube**, paste the ID, and choose **Approve YouTube extension**. Paste the generated pairing code into the extension popup and approve its loopback permission. On a normal YouTube watch tab, choose **Track this tab** and pause playback to save a position. **Disconnect YouTube extension** in MediaMark revokes the writer. After restarting MediaMark, approve and paste a new code. If Chrome restarts while MediaMark is still open, disconnect the old grant first. The browser profile used in the test was disposable.

The browser test uses explicit approval and the production worker and observer. It verifies a play/pause bookmark after reopening SQLite, rejection of an unapproved origin and mismatched source, replay without duplicate events, history read denial, and disconnect. All 13 Chromium scenarios, 86 frontend unit tests and 388 backend API and contract tests passed. Real installed pairing, automatic reconnection, titles and resume links remain open. [Pairing decision](../decisions/ADR-031-youtube-session-pairing.md)

## v0.4.4 Windows installer

The stable `dist/MediaMark-Setup.exe` includes the six Chrome extension files in `youtube-extension`. The setup file is 61,092,749 bytes with SHA-256 `e7a02830b968a4debcf6c81935b8bc7980c478fea9e271102f60c8409b7daddc`. Seven installer and frozen-sidecar checks passed. Read-only extraction verified the extension bytes and the frozen backend accepted a synthetic YouTube bookmark, denied history reads to the writer and rejected its request after disconnect. The regular installation remained at 0.4.3 during these tests. [Installation guide](../development/INSTALLATION.md)

## v0.4.5 YouTube titles

The user's v0.4.4 screenshot confirmed a paired YouTube session in installed History with a saved position of 3:18. It displayed the generic unidentified title and local-file placeholder. The updated extension supplies an observed title as private source metadata. History and Saved progress now display that title or the fallback **YouTube video**. Previously saved entries can pick up the title from a new observation of the same video in the same extension pairing. There is no remote lookup of older titles.

## v0.4.6 remembered setup and resume

The installed desktop remembers one Chrome extension ID under ADR-032. Chrome’s opt-in observer can discover the running backend across restarts. History and Saved progress open bookmarked videos at their saved whole second, including entries from earlier versions. [Setup instructions](../development/INSTALLATION.md) · [ADR-032](../decisions/ADR-032-remembered-youtube-and-resume.md)

The backend restart test checks a new port and token, retained source identity, bookmark continuity and revocation. A disposable Chromium profile tests automatic observer activation, pause capture and recovery after replacing the credential through a test discovery provider. The installer extraction test verifies the bundled extension and the frozen backend with a synthetic bookmark. Real installed Chrome native messaging and live YouTube resume remain acceptance checks.

The title and active video selectors passed on a live watch page. The Chromium test verifies Unicode titles, an older entry receiving a title, and duplicate events retaining the first accepted metadata. The History component test verifies the title, timestamp and absence of local file details. [Display metadata decision](../decisions/ADR-031-youtube-session-pairing.md)

The refreshed setup contains extension v0.1.1. It is 61,097,304 bytes with SHA-256 `00cda3a2e1b401a176c89a83b9cda82fe7b02a8c334b399299ac9f85ea36d04e`. The installer test verifies Unicode title and bookmark retention in the extracted backend. The installed app stayed at v0.4.4 during verification. [Update steps](../development/INSTALLATION.md)

## v0.4.7 bundled extension connection

The user confirmed installed tracking. The redesigned popup shows tracking off, waiting for MediaMark or connected. The desktop prepares the connection for its bundled Chrome extension and preserves existing approvals and revocation. The unpacked extension still needs to be loaded, with one-time tracking consent in Chrome. [ADR-033](../decisions/ADR-033-bundled-chrome-connection.md)

An isolated Chromium profile verified automatic tracking after relaunch, stable folder-based identity, popup status transitions and pause capture. The fixture substitutes native discovery. Backend checks cover first-run provisioning, remembered revocation and upgrades from an earlier disconnect. Verification of the upgraded installer in the user's Chrome profile remains open.

## v0.4.8 popup sizing

The Chrome toolbar popup uses a 320px intrinsic width and tighter vertical spacing. A disposable Chromium profile opens the actual toolbar popup and checks the compact collapsed layout.

## v0.4.9 permissions and thumbnails

The Chrome popup reuses its existing host grant on enable or resume. The app displays public thumbnails for visible saved video cards with a bounded local cache and a fallback for unavailable images. Tests cover existing-grant reuse in Chromium, writer denial, observed-ID validation, cache reopens and rendering. [ADR-034](../decisions/ADR-034-youtube-thumbnails.md)

## v0.4.10 extension reload recovery

The observer catches expired-context failures before they can reject the playback queue. Chromium tests check both a synchronous messaging error and a real reload from `chrome://extensions` while the same YouTube document stays open. Tracking resumes with the existing consent. [ADR-033](../decisions/ADR-033-bundled-chrome-connection.md)
