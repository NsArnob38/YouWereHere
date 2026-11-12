# B-043a: Desktop frontend visual foundation

2026-10-29. User confirmed automatic tracking works, then requested frontend development inspired by the supplied dark media-library screenshot. This bounded slice updates the interface before B-042 resume; it does not implement unrelated reference-image features.

## Changes

- `App.tsx`, `styles.css`: dark sidebar/workspace, orange accent, compact service status, active navigation, search-library entry, privacy footer, responsive layout, keyboard skip/focus and reduced-motion handling. All five navigation destinations work. Saved progress is a read view, not a playback command.
- `Dashboard.tsx`, `useMediaFeed.ts`: featured most recent session, actual loaded-page summary, media cards, selected file/folder details, independent History/Saved progress views, bounded polling/cancellation/retry/pagination. Unknown durations never acquire invented progress percentages.
- `Icon.tsx`, `MediaArtwork.tsx`: lightweight local SVG icon/landscape primitives. Decorative fallbacks remain offline; no remote artwork/font requests or extra packages.
- `Library.tsx`, `Connections.tsx`, `LocalServiceStatus.tsx`: coordinated visual treatment and semantic headings, preserving catalog confirmation, credentials, explicit setup/Pause/Forget and restricted service restart.
- `api.ts`: validate optional known duration before displaying a progress bar. No backend routes, storage schema, event contract, Tauri permissions or player behavior changed. Application identity/data root remain unchanged, so the new portable copy uses the existing library and saved opt-in.
- Frontend unit/API/navigation and browser tests cover the new boundaries; synthetic screenshot data exists only inside explicit tests.

## Validation

Frontend unit checks: 42 passed. TypeScript/Vite production build passes. Playwright: two scenarios pass: (1) real authenticated API/SQLite across service restart, catalog matching and connector owner/credential protection with only native IPC substituted; (2) explicitly synthetic populated/empty dashboard, session details, five-view navigation subset and 480-pixel no-document-overflow/no-external-request checks. No user media, history, preferences or credentials are used by these tests.

Browser screenshots under ignored `runtime/evidence`: `frontend-desktop.png`, `frontend-narrow.png`, `frontend-empty.png`, `frontend-library.png`, `frontend-connections.png` and the real-API synthetic `dashboard-simulation.png`. Wide/narrow dashboard, empty, Library and Connections images were inspected. These are browser rendering evidence, not native WebView2 acceptance.

Locked frozen-sidecar/Tauri release build passed. Fresh portable staging at `runtime/portable/MediaMark Frontend Preview` passed; staged native executable hash matches the release build. Artifact validation: 233 checks / 188 local links; Git whitespace check exit 0. Backend/Rust code is unchanged; their suites were not rerun and previous results remain historical. Native-owner testing was not run against the user's open app. No commit or push performed.

## Next steps / open gates

Close the older MediaMark and launch `runtime/portable/MediaMark Frontend Preview/MediaMark.exe`. Verify the actual saved VLC connection, file cards, navigation and keyboard behavior in the new native window. Tracking remains limited to MediaMark's lifetime. User confirmation of automatic tracking is recorded separately; native rendering of this frontend is still open. Clean-VM, normal window-close and remote CI remain open. B-042 validated open/resume is still pending; poster enrichment, category browsing, favourites, lifetime statistics, folder tools and Spotify are outside this slice.
