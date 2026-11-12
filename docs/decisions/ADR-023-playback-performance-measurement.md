# ADR-023: Measured playback read and projection reuse

2026-11-11. Accepted for B-044b / NFR-005. No schema, event-contract or policy-v1 change.

## Context and evidence

The user confirms the v0.3.2 audio fix works and requests the next hardening step. An isolated 100,000-event exploratory profile (500 sessions of 200 observations) measured session-history p95 311.715 ms, exceeding the 250-ms target. Writes were 27.916 ms and progress-page reads 10.309 ms. The original exploratory loop combined reads/writes; those values are comparative evidence, not proof of sustained 5-Hz writes.

## Decision

Read only canonical payload, ordinal, receipt and digest columns when constructing StoredEvent, avoiding unused ORM entity hydration. Preserve full per-session bounds, sequence order, immutable JSON interpretation and pure reducer behavior.

Pass the just-computed immutable SessionProjection into rebuild_progress inside the same writer UoW. Reuse it only when that exact session is selected by existing playable/device ordering. If a late observation belongs to another session, reduce the selected session as before. Catalog correction, replay and recovery keep the default full-reduction path. No persistent cache, retained repositories, new index or incremental algorithm is introduced. Keep completion history and receipt-derived timestamps unchanged.

Add an explicit developer benchmark in scripts/benchmark_playback.py. It always allocates a temporary root and accepts no data-directory argument; ignore the normal data override. Fixture-only validated canonical bulk rows are written under the owned lease/UoW and projected through normal replay before measurement. Exclude fixture generation from timing; assert event count, final position and integrity. Report 5 warmups, nearest-rank p95, actual writer cadence and platform versions. Final probe separates paced write and query phases so slow reads cannot silently reduce write cadence. It is not HTTP/native or concurrent-load proof. Do not put unstable timing assertions in CI.

## Remaining scope

Large individual sessions still require complete reduction and history diagnostics. Measure a long-session profile and leave failed targets explicit. Materialized diagnostics or incremental reduction would require a separate design, replay equivalence and migration review; they are not silently added here. No connector is enabled, user data inspected or native installation modified by this work. See [B-044b evidence](../planning/B044_PERFORMANCE_REPORT.md).
