# B-044e keyboard, focus and contrast hardening

Date: 2026-11-26. Release: v0.3.5. Scope: Home, grouped Library, player tools and Connections; [ADR-025](../decisions/ADR-025-keyboard-focus-and-accessibility.md), NFR-006/011.

## Changes

- Explicit page navigation focuses its heading; the skip link remains available. Opening a show focuses its detail heading; Back returns to search. Top search can return from details without remounting the Library. Polling and stale search requests do not steal focus.
- The player region receives focus on open/episode switch. Only acknowledged close returns focus to the current page heading. Existing save/cancel/metadata/handoff gates remain unchanged.
- Native video controls, editable content, modified and already-handled key events are excluded from the custom player shortcuts. One native volume control remains.
- Enabled controls have stronger solid boundaries, navigation focus rings stay inside the horizontal strip, import actions wrap, and long titles wrap/clamp without losing their full accessible names/detail headings. The hero watermark receives a dark backing.

Production files: App, Library, LocalFiles, LibraryBrowser, LocalPlayer, PlayerTools and styles. Regression files: corresponding unit assertions, the new accessibility browser scenarios, shared scoped contrast helper and the existing real-API generated-media scenario. Version manifests, requirements/ADR/backlog/progress/test-plan are updated. No backend/schema/dependency/privacy/collection changes.

## Validation method and limits

Unit tests verify focus destinations, no focus theft on refresh, search request ownership, player entry focus and native/editable/modified key exclusion. Browser tests use an explicit synthetic API/IPC fixture for keyboard-only skip/navigation/shelf/search/Connections, stale search intent across readiness failure/reconnection, 320px reflow and 200% **CSS** zoom (not a claim about every browser/OS zoom configuration). Existing generated-media browser tests use the real authenticated API and isolated SQLite; native IPC/media URLs are substituted as before.

Contrast checks use Chromium-resolved foreground/background/border colors, composite alpha through ancestors, and enforce 4.5:1 for checked enabled text and 3:1 for a control's border or fill against its surrounding background. Disabled controls are excluded. Gradients, sibling artwork, translucent opacity contexts and native video shadow controls are explicitly skipped. Screenshots are reviewed separately; neither this checker nor visual inspection establishes unmeasured pixel contrast, a full WCAG audit, NVDA/screen-reader behavior or native WebView2 acceptance. CSS focus outlines are checked for visible keyboard state, width and viewport bounds.

PASS on final source: all 73 frontend unit cases across 14 files (7.33 seconds) and all ten browser scenarios (56.8 seconds), including four new accessibility scenarios and six existing playback/audio/library/service regressions. Strict TypeScript passes. The keyboard walkthrough uses Tab/Shift+Tab/Enter rather than mouse clicks for its navigation assertions; separate contrast/reflow setup uses clicks deliberately. The reconnect regression uses a new API connection object after a failed readiness check and confirms that focus remains on navigation.

The checked Home, Library, Connections and real-API player states contribute 125 text-node and 17 enabled control-boundary measurements (including repeated elements across states). Minimum checked text ratio: 5.124:1; minimum checked boundary/fill ratio: 3.893:1. There are 96 explicitly skipped complex-background text measurements. See [raw scoped contrast evidence](../testing/accessibility/2026-11-26-browser-contrast.json); these counts are not coverage percentages or a whole-app compliance claim. Placeholder/native-control/complex-background contrast is not established by text-node checks.

Reviewed local synthetic screenshots: `runtime/evidence/a11y-focus-{home,library,connections}.png`, `a11y-reflow-{320,640}.png` and the generated-WAV `local-player.png`. Review caught long poster text escaping its intended area; three-line clamping fixes that while the full accessible name/detail heading remains. Screenshot evidence is development-only and not seeded on normal startup.

Full backend source, Rust unit/Clippy and native-owner suites are not repeated in this UI-only slice. The previous 542 backend source pass remains historical; fresh installer/frozen tests are recorded separately below. No installed application, credentials, VLC preferences or user database is inspected or modified. No commit or push is performed.

## Packaged release evidence

PASS: final locked Tauri/NSIS build, frozen Python staging, strict TypeScript and Vite. Seven fresh installer/frozen cases pass against the final rebuilt artifact in 16.05 seconds. Tests verify the matching native/frontend payload and relocated frozen backend without system Python on PATH, with isolated generated media and data. Earlier intermediate build checks are superseded by this final artifact; no installed wizard/upgrade or clean-machine success is inferred.

Canonical `dist/MediaMark-Setup.exe` v0.3.5: 23,657,497 bytes. SHA-256 `011f5cbe179e3a938da9df31015e88db51201b51c516f96a5b9e6ba7b55b6987`. Close MediaMark before running this stable installer, then launch the same MediaMark Start-menu app. Product/application/data/vault identities remain unchanged.

PASS: 353 design/artifact checks, including 308 local links and schema/constraint checks (not Mermaid rendering), plus Git whitespace validation. The final browser-run contrast measurements match the saved scoped evidence exactly. Total fresh checks for this slice include 73 frontend unit cases, ten browser scenarios and seven final installer/frozen cases; historical backend counts are not added to that total.

## Remaining gates

Native keyboard/screen-reader/video controls and installed upgrade/visual/clean-machine/remote CI remain open. Advanced catalog/import edit completion and connection setup/pause/forget transitions need a broader assistive-technology workflow audit; this slice does not certify all application interactions. B-044d's immediate native post-kill restart window, cold long-history latency and hours-long endurance remain open. No Spotify connection or user media/credentials is needed for these synthetic checks.
