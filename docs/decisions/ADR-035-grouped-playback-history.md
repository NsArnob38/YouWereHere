# ADR-035 — Expandable playback history

Accepted 2026-12-08 for FR-008.

History offers All activity, YouTube and Local files. The first two views group sessions by the device’s local calendar date. Local files groups VLC and MediaMark sessions by the recorded origin path, with the most recently watched folders first. Explicit season subfolders such as `Season 2` appear as expandable seasons of the show folder. Numeric season order comes from catalog metadata when present and clear folder or filename patterns otherwise. Same-named folders at different paths stay separate. Sessions without enough information remain visible.

The desktop requests authenticated, date-ordered session pages with an optional History source filter. Sorting and filtering precede pagination. A cursor includes the source, session start timestamp and ingest ordinal. Older pages append by session ID, with counts explicitly scoped to the rows loaded. Home and Saved progress keep their existing paging. Playback events and original folders require no changes.

Grouping uses references already saved by MediaMark. It neither scans local directories nor imports or relabels files. Inferred seasons organize this view only. Existing playback bookmarks and resume actions remain per session.
