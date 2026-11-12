# ADR-022: Player lifetime and bookmark restoration guards

Date: 2026-11-11. Accepted for B-044a, a bounded hardening slice of B-044.

## Evidence

Regression tests on v0.3.0 reproduced closing before an outstanding startup settles, restarting activation after unmount, enabling observations through Retry saving before metadata restore, and emitting zero for saved offsets at/beyond duration. These violate ADR-018/021's save-before-handoff and bookmark-preservation boundaries. This correction adds no feature or schema/event/policy change.

## Decision

Each mounted LocalPlayer owns an explicit lifetime record and startup promise. Closing cancels further client-side preparation/startup, waits for any already-issued startup result and closes its exact returned session before declaring close or invoking VLC/episode navigation. Failed cleanup retains the session ID for exact retry. No blanket close API or automatic player command retry is added. A synchronous close guard prevents overlapping finish actions; normal activation must settle before handoff.

Check lifetime after every activation await. An unmounted player must not issue a subsequent start or append observations. If a start already issued returns after unmount, close only that returned session. Background best-effort cleanup is not claimed as acknowledged user handoff; the backend retains its existing bounded shutdown/recovery behavior.

Repeated playing notifications during the same pending activation are idempotent: do not start another epoch or pause the media. Buffer recovery may send such notifications. A strengthened unit test reproduced the old unwanted pause; browser repeat checks exercise the complete playback path after this correction.

Track successful metadata restoration separately from readiness, which can be disabled by a failed sample. Retry saving may restore readiness only for a live publisher with confirmed metadata restore and no decoder error. It cannot manufacture startup/seek evidence. A saved position exactly at finite positive duration is restored and verified through seeked. A larger saved position or invalid duration blocks observations and retains the existing bookmark, with a truthful error/VLC path. No automatic clamping to zero or completion inference.

EOF submits actual position evidence and says saving, rather than claiming an acknowledgement before persistence resolves. Preparation cancellation stops the client wait/start; existing owned conversion may continue for session reuse until app shutdown under ADR-020. No new backend conversion cancellation semantics are claimed.

## Validation

Deferred-promise unit tests cover preparation cancellation, late startup cleanup, failed cleanup retry, unmount before/after activation start, pre-restore Retry saving and duration boundaries. The real-API/browser scenario holds a real startup response, closes while waiting, releases it and checks preserved progress; it also restores the exact end-of-file bookmark. Existing audio, episode-switch, catalog and service-restart scenarios remain required. Native speaker/WebView2 and installed acceptance stay separate. See [B-044a evidence](../planning/B044_PLAYER_HARDENING_REPORT.md).
