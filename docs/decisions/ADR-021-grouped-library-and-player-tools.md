# ADR-021: Grouped local library and playback tools

Status: Accepted, 2026-10-30. User addition to ADR-018/019; FR-024/025, B-051.

## Context

The user wants title cards instead of an exposed file list, with show details organizing seasons and episodes. They also request more capable in-app playback controls. Preserve exact-file bookmarks, offline operation and the existing bounded audio preparation path.

## Decision

Group imported episode references by their existing canonical parent series ID; other playables have their own card. Never merge different canonical identities because titles happen to match. Read the complete imported collection through bounded SQL queries before pagination, rather than grouping a loaded file page in React. Count distinct imported playables, not watches. Search/filter title cards on the server. Detail pages select seasons and use numeric season/episode (or absolute-number) cursors. Keep the advanced catalog and source-match tools behind a collapsed disclosure without discarding their form state.

`LocalMediaRepository` owns grouping, numeric paging and adjacent episode queries; `LocalMediaService` opens a read UoW and returns detached boundary values. Authenticated GET `/api/v1/local-library` and `/{group}` require `media:read`; `/api/v1/local-media/{asset}/neighbors` follows the existing `local:play` asset scope. No paths or secrets appear in these reads. Existing individual asset grants, schema, event v1 and policy-v1 remain unchanged.

`LibraryBrowser` renders title cards and show details. Artwork remains locally drawn decorative SVG, never claimed posters or fetched catalog metadata. Missing or moved file access is checked by the existing explicit playback action. The shelf does not promise physical availability.

`PlayerTools` owns ten-second seeks, supported speed choices, time remaining, capability-gated picture-in-picture, and keyboard controls scoped to the focused player. Keep native play/pause, fullscreen and the single volume control. Explicit local UTF-8 SRT/VTT selection is bounded to 1 MiB/10,000 cues, sanitized into text-only WebVTT and exposed by a session-only Blob track; revoke it on removal/unmount and reject stale reads. Permit `blob:` only in CSP `media-src`. No folder grant or remote subtitle request is introduced.

The user requested a clearer player layout. Group timing and supplemental controls with the video stage, show actual adjacent episode titles as button descriptions, and move help below the main controls. Keep the native video interaction and use wrapping groups at narrow widths.

Previous/Next chooses the adjacent imported episode in canonical numeric order, including real gaps and season transitions. It is a manual action, never autoplay or inferred completion. Pause, drain pending immutable samples and close the current epoch before selecting the destination. A failed save keeps the current player and requires retry; activation blocks switching until the new epoch is established. Actual rate/seek state goes through the existing publisher, preserving bookmarks shared with VLC and original source identity during audio compatibility playback.

## Consequences and verification

No migration or new runtime dependency. Pagination and ID-based grouping remain truthful beyond the displayed page. Unit/API tests cover boundaries, numeric cursors, save failure and subtitle limits; real-API browser scenarios cover season transitions, save-before-switch, seek/speed/keyboard/subtitle behavior and existing audio compatibility. Native WebView2 subtitle/PiP/fullscreen/hardware audio acceptance, installed upgrade, clean-VM and remote-CI gates remain separate. Embedded audio/subtitle track selection, remote posters, autoplay and universal codec support are outside this bounded change.
