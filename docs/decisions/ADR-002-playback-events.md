# ADR-002: Immutable evidence and ordered projections

Date: 2026-10-27. Status: accepted for design.

Context: Retries, seeks, rewatches, disconnects, clock changes and late events invalidate timestamp-only/max-position tracking.

Decision: UUID event identities, stable session bindings, monotonically sequenced session observations and a monotonic observation clock. Append normalized events with server receive ordinal; deduplicate using canonical typed content. Atomic event/projection transaction. Deterministic replay orders within sessions by sequence and ranks local sessions by first-ingest ordinal. Recovery markers distinguish inferred interruption from observed stop. Conservative active-time evidence and explicit completion evidence follow the versioned contract.

Consequences: Reducers can be tested without a player; progress can decrease intentionally. Reordering requires session recomputation. Active time can undercount; polling cannot prove attention. Previously unseen delayed sessions can rank too recently; sync/offline import needs a future policy rather than reusing local arrival order. Current mappings and recovery markers are replay inputs alongside raw events. Compare projected content ignoring rebuild execution timestamps; `updated_at` derives from the selected evidence's receipt time.
