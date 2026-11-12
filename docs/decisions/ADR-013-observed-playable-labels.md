# ADR-013: Observed filenames as provisional display labels

Date: 2026-10-29. Status: implemented locally; extends ADR-012's display behavior.

The user reports that live VLC progress is saved but Home only shows “Unmatched media”; the supplied desktop screenshot shows Ready and a paused VLC session at 0:33. B-041 deliberately discarded titles and paths from normalized evidence, but retaining the generic label everywhere makes different files impossible to distinguish. The user's request authorizes storing the observed filename locally as a display label. It does not authorize remote matching or history transmission.

Decision: derive a bounded, decoded basename from the validated local file URI. Remove display control characters, retain no parent directory/full URI and keep the label out of object repr/logs. Pass it as trusted connector metadata alongside the event through the same bounded retry queue. The wire event schema, canonical bytes/hash, IDs, raw stored JSON and ordering policy remain unchanged. HTTP event payloads still cannot supply a display-label field.

On a newly accepted event, update the associated provisional playable's existing display_title in the same UoW as event/projection insertion. Duplicate IDs do not change metadata or receipt/ordinal. An old generic item is refreshed when its source is observed again; no attempt is made to recover filenames from hashed identities. Existing queries already join display_title, so saved progress, session history and Library gain the label without a schema migration or rewriting events. Replay preserves current catalog labels.

Never overwrite a confirmed playable or an explicit manual match, including a manual match whose target remains provisional. Preserve identity_status=provisional for automatic labels: a filename identifies an observed file, not a confirmed movie/episode/catalog match. Users can still confirm or edit through Library. Failed reduction/commit rolls back the label along with the event. Labels are private local catalog data; no external metadata request, filename parsing/scoring or automatic canonical identity inference is added.

The initial fix uses the actual filename, not arbitrary provider title metadata. New files show their filenames automatically; old records with no currently observable URI retain their prior label until replayed by the player or manually edited. User live progress evidence is recorded, but full play/seek/restart and title display in the rebuilt native app remain user validation gates. See [title-fix report](../planning/B041_TITLE_FIX_REPORT.md).
