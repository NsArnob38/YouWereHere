# ADR-036 — Play local history at the latest bookmark

Accepted 2026-12-08 for FR-008, FR-009 and FR-020.

The original History design kept each session card and its date. [ADR-037](ADR-037-one-history-item-per-media.md) supersedes that presentation. The exact-file bookmark rule still applies. Use the newest VLC or MediaMark session with an observed position on the same device. A newer rewatch can save an earlier offset. Older observations and the existing per-playable progress projection remain intact.

**Play in MediaMark** resolves an existing local History session through a bodyless, authenticated endpoint with the local playback scope. The backend validates the recorded file and reuses or creates its MediaMark file reference without confirming the title. It never accepts a path or timestamp from the history action. The existing player reads the latest exact-file bookmark when playback starts, and its existing validation and seek confirmation apply. VLC resume through History uses the same exact-file bookmark.

An explicit History action can make that one recorded file available in Library. Existing catalog matches stay intact. A moved, unavailable or unsupported file fails without replacing a bookmark. Playback and prior sessions require no schema migration.
