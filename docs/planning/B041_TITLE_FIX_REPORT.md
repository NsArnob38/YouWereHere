# B-041 title display correction

Date: 2026-10-29. The user confirmed live progress saving and supplied a native screenshot showing Ready, a paused VLC session and saved 0:33, with only “Unmatched media” as its title. This establishes that subset of live/native behavior; it does not prove all seek/restart/EOF/control scenarios.

## Change

VLC observations now carry a private display label derived from the decoded filename alone. Worker retries preserve its association with the unchanged event. Intake updates the provisional playable label atomically with a newly accepted event; confirmed or manually matched items are protected. No raw event, hash, source identity, progress calculation, schema revision or dependency version changes. Existing progress/history/Library queries show the persisted label. “Unmatched” still describes catalog confirmation, not failure to observe the file.

Changed modules: `connectors/vlc/transport.py`, `worker.py`, `ingestion/service.py`, `ports.py`, `repositories/playback.py`. Regression coverage is in `tests/contracts/test_observed_labels.py`, existing adapter retry tests and the real HTTP-to-SQLite/reopen scenario. See [ADR-013](../decisions/ADR-013-observed-playable-labels.md).

## Validation and delivery

PASS: 371 backend tests using `pytest backend/tests --ignore=backend/tests/integration/test_native_owner.py -q`; 13 new label regressions are included. A further 52 targeted label/adapter/real-HTTP/frozen tests pass against the refreshed frozen runtime, including label-bearing lost-ack retry. Ruff check/format passes (60 Python files), TypeScript/Vite and locked native release build pass, and 214 artifact checks/169 local links plus whitespace/exclusions across 161 text sources and `git diff --check` pass. Frontend unit/Rust/browser suites were not repeated because their source/behavior is unchanged; their prior results are in B041_VLC_ADAPTER_REPORT.

Source and integration checks cover decoded basenames, private directories/control characters, new/existing labels, unchanged raw evidence/duplicate metadata, manual protection, transactional rollback, retry and persistence across database reopen. The native owner smoke is explicitly excluded during the user's live session, not marked passed. Tests read no user database or password. The filename still needs verification in the rebuilt native UI.

The candidate is copied without deleting or overwriting the running installation:

```powershell
& 'J:\Continuum\runtime\portable\MediaMark Title Fix\MediaMark.exe'
```

Close the older MediaMark window before launching the candidate; single-instance activation would otherwise focus the old build. It uses the same application data root, preserving saved history. Enter the VLC password only inside Connections again. The normal portable folder was left intact. All source changes remain uncommitted/unpushed.

After launching the updated build, reconnect VLC and leave the current file playing or paused for a fresh observation. Existing generic entries for that same source pick up the filename. Unobservable older files cannot be named from their hashes; play them again or edit through Library. No commit/push is part of this fix.
