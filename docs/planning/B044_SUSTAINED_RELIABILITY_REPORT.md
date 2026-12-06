# B-044d bounded concurrent and crash validation

Date: 2026-11-26. Runtime under test: v0.3.4. Developer validation only; no product, schema, dependency or installer change.

## Scope and method

`scripts/reliability_playback.py` always creates its own temporary roots. It accepts no normal data-root option and ignores `MEDIAMARK_DATA_DIR`. Canonical synthetic observations are seeded through the existing fixture helper under the database lease/UoW, followed by normal full replay. Seeding is excluded from performance measurements. No media, VLC, credentials, user database or network connection is used.

Each profile runs four workers together: accepted observations at requested 5 Hz, first history page at 5 Hz, first progress page at 5 Hz and exact retry attempts at 1 Hz. Pages contain at most 50 items. The first five operations per main worker are warmups; retry attempts have no discarded warmups. Report nearest-rank p95, actual first-to-last-start cadence, operation counts and deadline misses separately for each worker. Initial cold page measurements are separate from concurrent warm measurements. A retry attempt before the first accepted write can be a no-op; successful duplicate retries are counted separately.

Cold means an empty application reduction cache, not a rebooted operating-system/disk cache. Timed concurrent phases last 120 seconds each; fixture preparation, full-page postflight comparisons and crash checks are excluded from their latency distributions.

After the timed workload, verify the expected bookmark and unique event count, collect **all** history/progress pages, disable the cache, force full replay and compare every page result. Stream every raw event column, including canonical JSON, hash, ordinal and receipt, into a digest before and after replay. Check SQLite integrity and foreign keys. No body, path, event ID, credential or per-user history appears in the aggregate evidence.

## Deterministic termination and recovery

The runner creates three independently marked fixtures with private nonce bootstrap to an owned child process. Each child warms the production cache before accepting a tail event. Parent/child readiness checks establish the exact checkpoint, and a competing database open must fail while the child owns its lease. The parent terminates only that child and waits for process exit; no process enumeration, user-player control or broad cleanup is used.

| Termination point | Required durable result |
|---|---|
| After real event flush, before reduction | Tail event and all derived changes roll back |
| After reduction/projection staging, before commit | Tail event, bookmark and staged checkpoint roll back |
| After commit, before intake acknowledgement | Tail event and projection survive; exact retry returns duplicate |

Reopen with an empty cache, invoke the normal startup recovery entry point, preserve the committed position/duration/observed playing time, and close the old epoch as interrupted without inferring completion. New observations for a recovered uncommitted epoch must return `session_closed`; a fresh snapshot carries the retained offset with zero cross-epoch watch credit. Then verify full replay/API/digest equality and integrity again.

### Immediate reopen limitation

During small-scale testing an immediate open after forced termination transiently returned `storage_in_use` or `storage_initialization_failed`; a subsequent open succeeded without database/WAL/lock manipulation. The developer runner therefore probes only its owned fixture for at most two seconds at 25-ms intervals and discloses **every** failed startup code plus total reopen time. No production retry policy is changed. This is recovery after a bounded cleanup window, not proof of retry-free immediate native restart. That acceptance gate remains open; a persistent failure still fails the run.

## Executed evidence

PASS for the bounded local workloads and post-cleanup data recovery checks. Full raw aggregate evidence: [2026-11-26 sustained reliability](../testing/performance/2026-11-26-sustained-reliability.json). Environment: Windows 11 build 26200 AMD64, Python 3.14.2, SQLite 3.50.4.

| 100k-event profile | Concurrent elapsed | Accepted writes / duplicate retries | Write p95 | History p95 | Progress p95 | Cold history |
|---|---:|---:|---:|---:|---:|---:|
| 200 observations/session | 120.276 s | 591 / 118 | 25.462 ms | 19.713 ms | 15.126 ms | 206.079 ms |
| 10,000 observations/session | 120.331 s | 591 / 118 | 25.139 ms | 10.295 ms | 12.128 ms | 1493.668 ms |

Each fixture finishes with exactly 100,591 raw events. All history/progress pages agree with cache-disabled full replay; every raw-column digest, expected bookmark, SQLite integrity and foreign keys pass. Across the two profiles there are 1,182 new accepted observations and 236 successful duplicate retries. Each retry worker made 119 attempts; its initial attempt preceded the first available receipt and did no work.

| Worker | Normal actual Hz | Long actual Hz | Requested Hz |
|---|---:|---:|---:|
| Write | 4.917 | 4.920 | 5 |
| History | 4.928 | 4.918 | 5 |
| Progress | 4.923 | 4.920 | 5 |
| Retry attempt | 0.989 | 0.989 | 1 |

The main workers contribute 586-587 measured samples each after five warmups. Warm p95 latency targets pass at the **measured** cadence, which is slightly below the requested 5 Hz; this is not proof of an exact sustained 5-Hz guarantee. One normal-profile write exceeded the 200-ms operation budget (245.123 ms); long-profile maximum write was 139.377 ms. No other worker operation exceeded its rate interval. Actual cadence also captures scheduling gaps outside the timed operations. Cold long history remains slow; no performance policy was altered or diagnostic removed to pass a target.

| Killed child checkpoint (10k events each) | Expected tail result | Startup failed attempts | Reopen including cleanup retries | Recovery reduction |
|---|---|---|---:|---:|
| After event flush | Uncommitted event absent | 1 x `storage_in_use` | 159.732 ms | 310.078 ms |
| Before commit with staged cache | Uncommitted event absent | 1 x `storage_in_use` | 110.825 ms | 319.976 ms |
| After commit, before acknowledgement | Event survives; exact duplicate retry | 1 x `storage_in_use` | 155.802 ms | 300.727 ms |

All three owned-process lease, empty-cache reopen, interrupted-prefix, retained bookmark/observed-time, fresh-epoch and full-replay checks pass. The two uncommitted tails are rejected as `session_closed` after recovery rather than silently inserted into old epochs. The committed retry changes no event bytes, receipt or ordinal. Each forced kill required one disclosed startup retry; **retry-free immediate native restart remains unverified**. Recovery timing measures the reduction call separately; these values are not total desktop startup latency.

Source regression command:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests --ignore=backend/tests/integration/test_native_owner.py --ignore=backend/tests/integration/test_installer_payload.py --ignore=backend/tests/integration/test_frozen_sidecar.py -q
```

PASS: 542 source cases in 33.63 seconds, including 11 new probe cases and existing intake/cache/catalog/migration/backup/recovery coverage. Small probe tests perform real concurrent writes/reads and all three real child terminations. A sentinel normal data-root override remains byte-for-byte untouched; an unmarked private-worker root is rejected before database creation. Nine invalid dimension cases fail before fixture creation. Ruff and formatting pass across 90 Python files, including both developer probes.

Frontend/browser/Rust and fresh installer/frozen tests are not repeated: this slice changes no runtime/UI/dependency/package source or product version. Native-owner tests remain excluded to avoid affecting a running installation. The prior v0.3.4 package evidence remains historical and is not counted as new validation here.

PASS: 344 design/artifact checks, including 299 local links and schema/constraint checks (not Mermaid rendering); Git whitespace validation passes. The existing installer SHA-256 remains `075948ef6f81532fa369ce0a51229bf738adcb26e55da0228e49f9639438cb05`, matching the recorded v0.3.4 artifact.

## Release and remaining gates

This work changes only developer validation and repository documentation. The existing v0.3.4 installer is retained, without rebuilding or replacing the installed app. Two-minute profiles are bounded local service evidence, not hours-long endurance, authenticated HTTP/native IPC/UI, hardware power-loss, installed upgrade, clean-machine or remote-CI proof. Preserve those separate gates and the cold-history limitation. No Spotify setup or additional collection consent is required.

The stress streams use ordered playing heartbeats and exact retries; broader seek/pause/gap/terminal/manual-correction behavior remains covered by the existing contract/parity suites, not claimed as simultaneous native-player workload here. Next bounded work is keyboard/contrast accessibility review, alongside a separate isolated native restart acceptance check for the disclosed immediate-reopen window. Cold-history acceleration needs a separate design if prioritized. No commit or push was performed.
