# ADR-004: Foundation includes a simulation rehearsal

Date: 2026-10-27. Status: accepted for design.

Context: Blueprint section 9 places events in Phase 4, but section 10 asks the first coding slice to demonstrate simulated ingestion, projections and a dashboard before real VLC. Metadata-heavy catalog work could delay the first VLC milestone.

Decision: Deliver Phase 2 in bounded work items: prerequisites/packaging spike, service/storage/security, event DTO, synthetic ingestion/reducer, dashboard and Tauri lifecycle, then integrated validation. These borrow the minimal event path from Phase 4; Phase 4 remains the ordering/replay/recovery hardening gate. Phase 3 prioritizes offline catalog/confirmation; metadata clients are optional to the first demo. Phase 5 owns actual VLC tracking/resume and the first working milestone. Finish Phase 1 artifacts only in this iteration.

Consequences: Earlier executable evidence without pretending a simulated connector proves VLC. Phase labels remain aligned with the blueprint and backlog explicitly identifies the overlap. No browser, Android, Spotify, sync, AI or discovery runtime scaffolding is justified now.
