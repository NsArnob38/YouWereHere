# ADR-032 — Remembered Chrome approval and YouTube bookmarks

**Accepted** · 2026-12-07

The user requested automatic reconnection and one-click resume at the last saved YouTube position. This supersedes the session-only setup flow in ADR-031. The browser writer remains limited to the YouTube source and write access to playback events.

Chrome requests permission for YouTube pages and local HTTP during an explicit popup action. It persists the dynamic observer registration for its profile. An explicit approval in the installed Windows desktop app writes a current-user native messaging registration for exactly one extension ID. MediaMark owns the registration manifest and leaves unrelated registry entries alone. The local data directory and installation path must match the installed app to restore approval.

The backend starts with a new ephemeral port and scoped credential. It publishes them in Windows Credential Manager for the running process. Chrome retrieves them through a bounded native message from the approved origin. The helper checks the runtime PID and process creation time. The extension caches the grant in worker memory and rediscovers it when a connection fails. A stale or closed observation session starts a new sequence-zero snapshot. Disconnect disables writes, closes active observation sessions and removes approval. Desktop shutdown clears the runtime grant while preserving consent.

The observer saves pauses and seeks, samples advancing playback periodically and closes the session on navigation when delivery is available. Closing Chrome abruptly can leave the bookmark at the last acknowledged sample. Observation covers regular YouTube watch pages and uses the existing ad and identity checks.

Playback projections expose the validated video ID for YouTube rows alongside the existing position. The desktop builds a canonical HTTPS watch URL with `v` and `t` from those fields and opens it through a main-window Windows command. Timestamps use whole seconds rounded down. Previously stored rows work without a schema migration or metadata lookup. The browser and YouTube control playback after the desktop opens the URL.

Tests isolate databases and browser profiles and can substitute native discovery and registration. Installed application and real YouTube acceptance remain separate. [Chrome native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)
