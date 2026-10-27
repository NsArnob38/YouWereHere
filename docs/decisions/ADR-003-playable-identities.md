# ADR-003: One playable identity for episode-level progress

Date: 2026-10-27. Status: accepted for design.

Context: Blueprint's preliminary media progress FK could conflate episodes with a parent series and lose unmatched-file progress. Separate episode/movie/track progress FKs would weaken integrity.

Decision: `playable_items` represents every observable unit; episodes reference parent series, others may reference canonical works. Every source asset resolves to a provisional or confirmed playable. Progress is unique per playable/device. Manual matches append revisions, update the current source mapping, then rebuild affected projections without modifying raw events.

Consequences: Tracking precedes enrichment; unified progress FK. Provisional duplicates are possible and need explicit confirmation. Series progress is a future aggregate, never a writable playback offset. Current confirmation state is authoritative for historical display; an audit of previous mapping revisions is retained. A richer bitemporal catalog is unnecessary for the first milestone.
