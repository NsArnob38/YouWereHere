# Inconsistencies, risks and open questions

Recorded 2026-10-27. These are design limitations/questions, not claims that an integration has been tested. Owners are planned implementation roles; no team staffing is assumed.

| ID / severity | Finding | Decision, mitigation, owner and validation gate |
|---|---|---|
| R-01 High | Phase table puts events in P4 while first coding slice needs them immediately. | ADR-004: minimal simulation path P2, hardening P4, real VLC P5. Owner: architecture; resolved design inconsistency. |
| R-02 High | Preliminary progress references media while episodes need individual offsets; unmatched files lack canonical title. | ADR-003 playable identity, provisional records, non-null per-device progress keys. Owner: data; SQL/confirmation tests P2–3. |
| R-03 High | A later position/time is not necessarily better progress; polling cannot prove attention/end. | Sequence/monotonic evidence, conservative active time, versioned completion inference. Owner: event pipeline; permutations/seek/EOF tests P4–5. |
| R-04 High | Tauri cannot assume Python on user machines; Rust/toolchain/WebView2 not established. | Frozen sidecar proof on a clean Windows VM, private bootstrap, owned shutdown. Owner: desktop; early P2 spike. Packaging failure blocks release claims, not pure API tests. |
| R-05 High | VLC versions/responses may omit stable URI or confuse stop, EOF, seek and file switch. | Read status plus playlist if required; capture sanitized fixtures from actual release. Version-pinned read/control probe P5 before adapter implementation. Unknown EOF stays incomplete. Owner: VLC. |
| R-06 High | Loopback CORS alone cannot authenticate local requests; DNS rebinding, leaked token, excessive Tauri permissions. | Runtime credential, Host/Origin allowlists, scope checks, capability/CSP review; negative API tests P2. Same-user OS compromise outside threat model. Owner: security/backend. |
| R-07 Medium | Path-only identity breaks on renames, duplicate encodings, moved files and UNC paths. | Device/endpoint path normalization, explicit rematch; never claim content identity. Support local files first; characterize Unicode/case/missing path P5. Fingerprinting deferred. Owner: catalog/VLC. |
| R-08 High | SQLite WAL copy, failed migrations or two desktop instances risk data safety. | Single-instance + DB ownership, transactional migrations, online backup/restore integrity tests; network-share DB rejected. Owner: persistence; P2 gate. |
| R-09 Medium | Delayed/reordered events, producer restart and write failures can produce gaps or stale state. | Immutable retries, explicit closed-session response, startup interruption, pending sequence 0 and gap-aware reducer. In-memory retry queue bounded to 1000 events; overflow reports dropped observation gap and reconnects with new session, never silently reports success. Durable connector spool is deferred; uncommitted observations may be lost on process crash. Owner: ingestion; P2/P4. |
| R-10 Medium | Multiple VLC processes may share configuration/ports and mix sessions. | First milestone supports one explicitly configured loopback endpoint; detect conflicts and report unsupported. Multi-instance auto-discovery deferred. Owner: VLC; P5. |
| R-11 Medium | Extension localhost access, permissions and service-worker lifetime change; YouTube pages and ads vary. | Recheck official browser policies and pairing design at P6, then real multi-tab tests. Do not assume Data API supplies private history. Owner: extension; unresolved until P6. |
| R-12 Medium | Spotify restrictions/API quotas/licenses and provider synopsis availability change. | Optional adapters only, official API review at implementation, cache/rate-limit/attribution, manual offline fallback. No release dependency. Owner: metadata/integrations; P3/P8. |
| R-13 High, deferred | Cross-device sync conflict policies and AI spoiler leakage are not solved by local event ordering or metadata APIs. | Separate future ADRs, permission model and regression suites. Keep P9–10 out of current implementation. Owner: future sync/continuity. |
| R-14 Medium | Append-only storage grows; private database is not encrypted. | No silent pruning. Benchmark 100k events, report size, design explicit retention/export/delete before P12. OS profile permissions only initially; encryption remains a separate decision. Owner: persistence/privacy. |

## Defaults that permit incremental implementation

- Track only while CONTINUUM runs; disabling connection stops polling. Background/tray collection requires an explicit future requirement.
- One configured VLC HTTP endpoint; local files first. No automatic remote streams or library scanning.
- Default 1 s poll, 2 s dashboard refresh, 5 s maximum interval credit; 2 s media-time tolerance. These are testable policy v1 values, adjustable only with evidence and versioned replay.
- Natural end alone may mark a session complete only under the documented evidence rule; stop and near-end position alone do not. Ambiguous end remains incomplete.
- Metadata and artwork may be absent. Manual title confirmation is sufficient for the first demo.

## Questions to settle with evidence

1. **P2**: Which Python minor and frozen bundler work with the chosen pinned dependency set on Windows? Launcher lists 3.14 and 3.11, while default Python is 3.11; do not silently lower the 3.12+ requirement.
2. **P2**: What exact production Tauri Origin, Rust build tools, WebView2 distribution behavior and clean-VM startup constraints apply? Verify in an actual build.
3. **P5**: Which installed VLC release exposes reliable URI, timing, rate and EOF evidence? What open-then-seek sequence works, and at what accuracy? Publish support matrix before declaring support.
4. **Before release**: Does the user want encrypted history, explicit deletion/retention and collection after window close? These need user input before extending the first milestone; current defaults above are sufficient for Phase 2.

Primary sources checked for architectural feasibility: [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/), [sidecars](https://v2.tauri.app/develop/sidecar/), [VideoLAN requests](https://github.com/videolan/vlc/blob/master/share/lua/http/requests/README.txt). Documentation is not runtime proof; changing provider/browser policies must be checked at the relevant future phase.
