# ADR-024: Long-session acceleration design and replay-equivalence gate

Date: 2026-11-19. Status: accepted and integrated locally in v0.3.4; warm runtime targets pass; cold/native/soak gates OPEN.
Scope: B-044c design/parity slice, following ADR-010/023. No runtime/schema/policy change in this slice.

## Problem

B-044b measured 175.608-ms write p95 and 1554.027-ms session-history p95 with 100k stored observations distributed over ten sessions. Full session hydration/reduction happens during intake, progress rebuilding and history diagnostics. Removing duplicate work helped normal histories but did not solve long sessions. Keep all observations and diagnostics; changing policy or truncating history is not an optimization.

## Options reviewed

| Option | Benefit | Cost or limitation | Decision |
|---|---|---|---|
| More loop/JSON micro-optimization | Small change | Still reads full histories on each append/query | Insufficient alone |
| Hide diagnostics or cap history | Lower read cost | Changes truthful API behavior and accepted evidence | Reject |
| Persisted reduction checkpoints | Fast warm/cold summaries | Needs a new Alembic revision, backfill, schema verification, upgrade/backup/recovery and parity evidence | Defer until necessary |
| Bounded database-lifetime cache with indexed neighbors and pure append state | Avoid full scans on warm in-order work; no schema upgrade | Cold misses and invalidated sessions still need replay; transaction discipline must be proved | Selected implementation direction |

## Decision

Proceed with a bounded process-local cache of immutable reduction values owned by the leased Database, not a global cache and not ORM objects. Pair it with indexed nearest-neighbor validation for in-order intake. Use an append step only after authentication, canonical ID/hash retry checks, binding/recovery checks and normal event validation. Tail append is a raw-sequence property, not the last effective projected sequence: suffixes after a terminal event must still advance the raw watermark without changing the bookmark.

An exact retry is still acknowledged before recovered-session rejection. Out-of-order insertion, a stale or mismatched checkpoint, unknown provenance or a recovery change triggers full replay or the existing binding/closed/conflict error as appropriate. Keep the current full reducer as the oracle and fallback. Manual catalog correction, recovery and replay must preserve receipt-derived timestamps, first-ingest ranking and completion history.

Cache updates must publish only after a successful writer commit. Read-only population is permitted only on an exception-free UoW with proved absence of mutations. Rollback/commit failure discards staged state; invalidation may conservatively cause a cold miss. All access stays under the existing database lease and thread-owned UoW/write lock. Clear on close and never reuse across database roots or ownership epochs. Use LRU eviction at a maximum of 128 sessions; retain only one prior raw observation and a bounded projection/diagnostic set per entry, not full event arrays.

See [the implementation contract](../architecture/SESSION_ACCELERATION.md) for required state, invalidation and transaction behavior. The current iteration introduces a test-only append candidate and differential tests; it does not wire a cache into production or change the shipping version.

## Migration review

The selected cache is disposable and not persisted. Runtime implementation therefore needs no new table/index/column, no migration and no modification to applied revision 0001 or its guarded runner. Existing `(session_id, sequence)` uniqueness supports the planned neighbor lookup. A future decision to persist summaries requires a separate ADR and explicit prior-revision/backfill/backup/rollback/new-copy-restore proof before changing schema verification. Avoid adding persistent state merely to remove a warm-query bottleneck.

## Design gate evidence and limits

The test-only candidate matches the unchanged full reducer across 50 deterministic cases: 5,280 randomized prefixes, 960 permuted insertion prefixes, recovery boundaries, binding/duplicate rejection and four 10k-observation histories. Adjacent reducer/intake/catalog suites also pass (103 cases together). An isolated pure-reduction probe reports approximately 9.8 microseconds p95 per candidate append versus 4166.3 microseconds for full 10k-row reduction on this machine. It excludes SQLite, transport, locks, cache lookup and commit; it does not close the failed application performance targets.

## Required next gate

Implement cache ownership/staging/invalidation and indexed neighbors as a bounded follow-up. Prove rollback, failed commit, eviction, restart/recovery, concurrent retries, manual remapping and cached/full API equivalence. Then rerun normal/long and concurrent/cold profiles against the actual runtime. B-044c performance acceptance and full B-044 remain OPEN. No external connection, secret, user database access or new consent is needed for those tests.

## Runtime continuation - 2026-11-19

B-044c runtime integration is implemented locally in v0.3.4: indexed neighbor validation, pure append state, a Database-owned 128-entry LRU and commit/read-only publication guards. Schema, event contract and policy-v1 remain unchanged. Cold, late, recovered and invalidated histories retain full replay. The prior design-only status above is historical. See [runtime validation and measurements](../planning/B044_LONG_SESSION_RUNTIME_REPORT.md) for acceptance and remaining release gates.

## B-044d validation method - 2026-11-26

Extend the developer-only evidence with bounded concurrent writer/history/progress/retry profiles and real owned-process termination after flush, before commit and after commit/before acknowledgement. Compare all paginated results and every stored event column against cache-disabled full replay after workload/recovery. Always allocate marked temporary fixtures; never take a normal data-root CLI argument or touch user players/settings. The private child receives only a nonce-marked synthetic fixture bootstrap.

An immediate post-kill reopen transiently failed during local testing. The runner discloses failed startup codes while probing its owned root for at most two seconds, without deleting sidecars or changing runtime retry policy. Treat this as recovery after cleanup, not retry-free native restart proof. Report warmups, actual per-worker cadence, cold reads and bounded duration separately; no latency assertions in CI and no hours-long/native/HTTP/clean-machine claim. See [B-044d method and evidence](../planning/B044_SUSTAINED_RELIABILITY_REPORT.md). No schema, policy, dependency or product behavior change is selected.
