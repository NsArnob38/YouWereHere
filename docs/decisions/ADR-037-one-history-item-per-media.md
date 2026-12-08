# ADR-037 One History item per exact file or YouTube video

Accepted 2026-12-08 for FR-008, FR-009 and FR-015.

History and Home recent activity show one item for each device and normalized local-file identity across VLC and MediaMark, or each YouTube video ID across connections. Distinct files remain separate even if confirmed as the same title. The backend selects the latest activation for each item before taking a page. Its watch date controls sorting and placement in History. For the bookmark and its duration, the backend selects the latest activation with a known position. Rewatches and backward seeks can decrease the saved position. An activation without a known position keeps the previously observed offset.

Source filtering and date/ordinal cursors apply to the consolidated list. The desktop uses the returned identity to merge refreshed items with already loaded pages. Local playback resolves the bookmark when opening, VLC resume refreshes it after pending samples are saved and verifies the position once VLC starts playing, and YouTube resume uses the saved video ID and offset.

Raw events, playback sessions, and canonical progress retain their existing storage and projection semantics. The unfiltered sessions read remains available for developer and diagnostic callers. This change requires no database migration. History reads now consider existing sessions before applying their page limit. A persistent history projection would require separate measurement and a separate storage decision.
