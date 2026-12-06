# Long-session acceleration implementation contract

Design for B-044c under [ADR-024](../decisions/ADR-024-long-session-acceleration.md). Implemented locally in v0.3.4. The full reducer remains the independent cold/fallback oracle. See [runtime evidence](../planning/B044_LONG_SESSION_RUNTIME_REPORT.md) for measured acceptance and remaining gates.

## Invariants

1. Canonical events, receipts and ordinals are immutable. Event insertion and projections commit atomically. Duplicate/sequence/binding/recovery checks preserve the existing contract.
2. Cache values contain domain values and scalar metadata only. No Session, repository, open connection, file handle, credential, title or file path is retained.
3. A cache miss is a full replay, not a partial projection. Preserve diagnostics on all pages, even on a cold miss or recovery. Never cap accepted event history to make the page faster.
4. Progress is selected through the current source-to-playable mapping and first-ingest ordering. Never cache a series-level bookmark, maximum position, selected playable identity or a cross-session aggregate that can bypass a manual correction.
5. Pure append state must match every SessionProjection field from full policy-v1 replay, including the selected evidence receipt, diagnostics, duration, first terminal prefix and natural-end completion. No new completion inference or watch-time policy.

## Cache ownership and record

One Database ownership epoch owns one LRU (maximum 128 sessions). Its key includes the session ID; each value also binds the database epoch, policy/implementation fingerprint, source/device/connector/key/schema binding and recovery descriptor. Check the authoritative binding before using a cached value. A closed or replaced Database cannot share entries with a new instance, even if UUIDs or filesystem paths happen to match.

The immutable checkpoint contains:

| Field | Purpose |
|---|---|
| Database epoch and policy fingerprint | Prevent reuse after root/lease/policy changes |
| Session and immutable source binding | Prevent cross-session/device/connector reuse |
| Raw count, highest sequence and latest ingest ordinal | Track the accepted raw history, including terminal suffixes |
| Recovery descriptor | Keep interrupted prefixes separate from live append state |
| Origin-present flag | Missing sequence zero stays pending until full replay can include it |
| Previous raw StoredEvent | Supply adjacent rate/position/state evidence for a tail append |
| SessionProjection | Retain effective state, last position/receipt, active time and bounded flags |

Metadata must be loaded/updated from accepted writes under the owned UoW. An ordinal alone is insufficient: a late lower-sequence insertion gets a new ordinal and can change the effective prefix. Projected `last_sequence` is insufficient after terminal suffixes because it intentionally remains at the effective terminal event. The implementation must distinguish these values explicitly.

## Intake algorithm

```mermaid
flowchart TD
  A[Authenticate and validate normalized event] --> B[Check event ID and canonical hash]
  B -->|Exact retry| R[Return existing receipt]
  B -->|Conflict| E[Existing conflict response]
  B -->|New event| C[Check recovery and immutable binding]
  C --> D[Read exact sequence and nearest preceding and following neighbors]
  D --> F[Validate sequence and monotonic constraints]
  F --> G[Append immutable event within writer UoW]
  G --> H{Valid matching checkpoint and raw tail append}
  H -->|Yes| I[Pure append step]
  H -->|No| J[Full sorted replay]
  I --> K[Save session and selected playable progress]
  J --> K
  K --> L[Commit event and projections]
  L --> M[Publish staged immutable checkpoint]
  K -->|Failure| N[Rollback and discard staged checkpoint]
```

Nearest preceding/following checks are sufficient only because every accepted session has already enforced nondecreasing monotonic time across sequence neighbors. Query the exact sequence too; retain SQL uniqueness as the final authority. Use the existing session/sequence index and bounded results. Cold/unknown provenance must not silently assume an invariant that has not been established. Keep the existing authoritative event-count limit query initially; constant-time pure reduction does not make every database operation constant time.

Injected reducers used by tests/fault injection must still execute. They must not accidentally hit a fast path that bypasses the injected failure or publishes a checkpoint produced by a different reducer. The default full reducer remains an independently testable oracle until integration equivalence is demonstrated.

## Transaction publication

| Situation | Required cache result |
|---|---|
| Successful write/commit | Publish only the state derived from that committed event set |
| Failed reducer/SQL flush/commit | Drop every staged value; retain no uncommitted position, flag or raw watermark |
| Explicit or default rollback | Drop staging; conservative invalidation is allowed |
| Read-only UoW, no exception or writes | Publish a cold-loaded state after the read completes |
| Read after uncommitted writes in the same UoW | Use its private overlay if valid; do not publish until commit |
| Exception after a read | No new read-derived cache publication |
| Eviction or memory-bound pressure | Fall back to full replay; no correctness change |
| Database close, lease loss or root replacement | Discard the ownership epoch and every entry |

Do not infer that a UoW was read-only from `Session.dirty` at exit: a flush can clear that collection after a write. Track write intent and executed mutations explicitly, including Core/test-fixture writes. Unknown mutation paths conservatively invalidate the affected cache or entire epoch. No background worker may publish derived state outside its thread-owned UoW. Clear/discard staging before releasing the existing write lock.

## Invalidation and fallback

| Trigger | Required behavior |
|---|---|
| Ordered append with known origin | Extend using adjacent evidence; preserve accumulated flags |
| Ordered append with missing origin | Remain pending; never fabricate sequence zero |
| Tail gap | Preserve the exact policy-v1 gap diagnostic and lack of interval credit |
| Late gap fill, late terminal or sequence <= raw watermark | Full replay after normal validation; replace checkpoint only after commit |
| Terminal suffix | Preserve terminal projection/receipt/completion; advance raw metadata and `after_terminal` |
| Recovered session | Exact retries keep existing precedence; reject new observations as today |
| Connector disable/startup recovery | Rebuild the authoritative interrupted prefix; invalidate affected sessions |
| Manual remap | Read current mapping and rebuild both affected playable groups; invalidate source-session entries conservatively |
| Explicit replay or raw maintenance/fixture writes | Invalidate before reuse and rebuild through the full reducer |
| Binding/policy/schema mismatch | Never apply the old checkpoint; use existing errors or a validated cold reload |

## Warm and cold read behavior

Session rows and their catalog labels continue to come from the database. Warm history diagnostics may use only an exact current checkpoint; progress selection continues to use current mappings and existing receipt rules. Cold entries, restart, eviction and invalidation can cost a full replay. Measure and disclose that cost; do not relabel a cold result as a warm guarantee.

## Release acceptance for runtime integration

- Cached and forced-full session/progress API results must agree under gaps, nulls, seeking, rates, terminal suffixes, recovery, replay and manual correction.
- Inject reducer, flush and commit failures after warm cache hits. Verify no speculative state survives, exact retry is durable/idempotent and raw bytes/ordinals do not change.
- Interleave retries/readers using isolated real databases; prove cache state cannot cross roots, epochs, threads or rolled-back UoWs.
- Enforce the 128-entry bound and verify eviction/restart always fall back safely. Include direct fixture/Core mutations to exercise conservative invalidation.
- Run the existing 100k-event normal and 10k-observations-per-session profiles against the integrated runtime, with 5 warmups/30 samples and actual 5-Hz cadence. Report cold and concurrent/soak behavior separately. NFR-005 remains open until actual write/history p95 meets its targets.
- Run migration/backup/recovery regressions even without a new revision; preserve revision 0001 and its fingerprint. If persistence becomes necessary, design a new migration before implementation.

Prototype and evidence are in [the B-044c report](../planning/B044_LONG_SESSION_DESIGN_REPORT.md). They prove the pure append design's tested parity only; transactional cache behavior is now covered by the linked runtime report.

## Runtime ownership and mutation tracking

The Database object itself supplies the ownership epoch; no epoch is shared or persisted. `ReductionState` retains the policy tuple and previous immutable event binding. `ReductionView` stages bounded entries under the existing writer lock. Repository write scopes record intent even for SQL no-ops; Session before-flush and engine mutation hooks catch ORM/Core mutations, with conservative invalidation outside known scopes. Read-only publication additionally rejects dirty/new/deleted objects and exceptions. Connection metadata is detached at UoW exit. Unknown writes invalidate the generation so a captured pre-append state cannot survive them. Recovery and explicit replay retain full reduction. No applied migration changes.

## Bounded concurrent and crash validation

The developer-only [B-044d runner and report](../planning/B044_SUSTAINED_RELIABILITY_REPORT.md) extend this evidence to sustained concurrent writes/reads/retries and real process death at flush/commit boundaries. Cache-disabled replay compares all pages and immutable event columns. Every post-kill startup retry is disclosed; a bounded fixture cleanup window does not establish immediate native restart success. No runtime retry or cache policy changes follow from this validation alone.
