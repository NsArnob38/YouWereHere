# ADR-015: A media-focused desktop visual foundation

2026-10-29. Accepted for user-requested B-043a. The user confirms automatic tracking works and explicitly prioritizes frontend development using a dark media-library screenshot as inspiration. This reprioritizes the next UI slice before B-042 resume controls; it does not claim the entire VLC milestone is complete.

## Decision

- Keep the current React/TypeScript/Tailwind/Tauri stack, authenticated API client and memory-only bootstrap. Add no dependencies, external fonts, artwork providers, permissions, database changes or player commands.
- Use a charcoal desktop shell, fixed sidebar, warm orange accent, compact service status, featured last-observed session and responsive media cards. Navigation exposes actual Home, Library, Saved progress, History and Connections views. Do not add inactive movie/series/tools/sync controls from the reference.
- Separate a bounded `useMediaFeed` read/poll/pagination hook from presentation. Home reads both existing feeds; dedicated History and Saved progress read only their own feed. Preserve cancellation, no overlapping polls, sanitized errors, loading/empty/retry and cursor navigation. Navigation resets document scroll.
- Feature the newest session only from the first descending session page; never infer recency from UUID-sorted progress. Summary values explicitly describe loaded pages, not lifetime analytics. Display recorded offsets and observed time; no watch/favourite counts or guessed percentages. Render a progress bar only with a validated known duration. Do not label stop as completion or provide a pretend resume button.
- Use original, code-drawn SVG landscapes as decorative fallback art. They imply no canonical identity and require no network. Titles and file details remain actual authenticated local data, rendered as text; uncertain matches stay marked. Real poster/thumbnail enrichment remains B-050 or a separately approved local-artwork feature.
- Share styling across catalog and connector forms without changing their writes/consent behavior. Preserve clear password handling, manual match revision workflow and service restart. Include keyboard focus, skip link, semantic headings and reduced-motion support. Narrow windows retain working navigation.

## Evidence boundary

Frontend unit tests, real API/browser workflow and explicit synthetic visual fixtures verify behavior and allow local screenshot review without accessing user data. Synthetic preview records are test-only and never seeded on normal startup. Packaged release build and user verification remain distinct from browser screenshots. Keep native window-close/clean-VM, remote CI and full resume acceptance gates open. See [B-043a report](../planning/B043_FRONTEND_REPORT.md).
