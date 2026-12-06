# B-044c design and replay-equivalence gate

2026-11-19. Continuation of the next ready hardening item, following B-044b. Runtime remains v0.3.3; NFR-005 long-session targets remain OPEN.

## Completed in this slice

- Reviewed full policy-v1 reduction, intake/progress selection, existing UoW ownership, recovery and guarded revision 0001 before proposing acceleration.
- Recorded [ADR-024](../decisions/ADR-024-long-session-acceleration.md): bounded database-lifetime cache plus indexed neighbor queries is the first implementation direction; persistent checkpoints are deferred rather than silently introducing a migration.
- Wrote the [implementation contract](../architecture/SESSION_ACCELERATION.md), covering immutable checkpoint fields, raw versus effective sequence watermarks, commit-only publication, read-only proof, rollback/eviction/root ownership, manual remaps and full-replay fallbacks.
- Added a test-only constant-state append candidate in backend/tests/performance, checked against the unchanged production reducer. No application import or runtime cache is introduced.

## Executed parity evidence

50 new deterministic cases pass: 24 randomized histories checked after every append (5,280 prefixes); 12 shuffled histories including a late terminal (960 insertion prefixes); four recovery boundaries; six duplicate/binding/schema guard cases; four 10,000-observation histories preserving the last non-null receipt. These cover pauses, seeks, null positions/durations, rates including subnormal values, gaps, missing origin, terminal suffixes and clock skew. A late insertion uses full loading before further append comparisons.

Together with the existing reducer, transactional intake and catalog suites: **103 passed in 5.09 seconds**. All fixtures are synthetic and use no user history, credentials, files, player or network. This is differential evidence for these cases, not a mathematical proof of every input or proof of transactional cache behavior.

## Isolated candidate timing

Raw evidence: [pure append timing](../testing/performance/2026-11-19-append-candidate.json). Windows 11 build 26200, Python 3.14.2; 10,000 initial observations, 5 warmups and 30 measured paired operations. Full reduction p95 **4166.3 microseconds**; candidate append p95 **9.8 microseconds**. All paired projections matched; the candidate retains one prior observation plus the bounded projection.

This measurement excludes SQLite event decoding/queries, authentication, locks, commit and cache bookkeeping. It therefore does not demonstrate that the application's 175.608/1554.027-ms long-session write/history p95 has changed. The full replay kernel accounts for only one part of the path; indexed neighbor lookup and exact cached diagnostics are essential follow-up work.

## Files and next step

New files: ADR-024, SESSION_ACCELERATION.md, this report, three test/probe files and synthetic timing JSON. Updated traceability, backlog/progress and engineering instructions distinguish design/parity completion from runtime acceptance.

Next bounded task: B-044c runtime integration. Implement the database-owned LRU, UoW staging/invalidation, indexed neighbor checks and guarded append step, then prove failure/concurrency/cold/replay parity and rerun actual service benchmarks. No persistent schema change is selected. No installer rebuild, version bump or user update is required for this design-only slice. No commit/push is requested or performed in this turn.

## Validation scope

PASS: Ruff check/format for all three new test/probe files; 103 targeted candidate/reducer/intake/catalog cases; 325 artifact checks covering 280 local link targets and the six existing Mermaid source files; git diff whitespace checks. The paired pure-reduction measurement was saved as synthetic JSON with explicit database/runtime integration flags set to false.

Not repeated: full backend, frozen/installer, browser, frontend/Rust and migration suites, because no application/schema/native/UI source changed. They remain required when the runtime integration is implemented. No application performance improvement, native playback result, migration, installed update or clean-VM success is claimed in this slice. The design gate is complete; B-044c runtime correctness/performance and NFR-005 remain open.

## Runtime continuation - 2026-11-19

B-044c runtime integration is implemented locally in v0.3.4: indexed neighbor validation, pure append state, a Database-owned 128-entry LRU and commit/read-only publication guards. Schema, event contract and policy-v1 remain unchanged. Cold, late, recovered and invalidated histories retain full replay. The prior design-only status above is historical. See [runtime validation and measurements](B044_LONG_SESSION_RUNTIME_REPORT.md) for acceptance and remaining release gates.
