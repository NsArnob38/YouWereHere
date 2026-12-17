# ADR-045 Windows desktop focus

Accepted on 2026-12-15.

MediaMark's active product scope is the Windows desktop application and its companion YouTube browser extension. Prioritize reliable local playback, VLC tracking, the library, History, and saved-position resume. The desktop app retains offline guest access and optional account sign-in.

Retire Android development, tablet acceptance, and PC-to-tablet sync from the active roadmap. Retain the Android prototype and the Supabase bookmark schema as historical work. This decision does not require deleting code or data, changing the hosted schema, or changing Windows authentication.

The next milestone is Windows release verification. Use isolated data to verify a clean installation and an upgrade that preserves bookmarks. Check native playback and restart recovery, then verify one-time Chrome consent across restarts and timestamped resume on a live YouTube video. Record clean-install, upgrade, and live connector results separately from installer extraction and browser fixtures. See [the backlog](../planning/BACKLOG.md).
