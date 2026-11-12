# ADR-019: Folder import and reviewed filename suggestions

Date: 2026-10-30. Status: accepted, user-requested extension of ADR-018.

The user requests selecting folders and interpreting filenames such as `Neon Genesis Evangelion S01E01 1080p Bluray FLAC 2.0 x265 - Ryuuga` as a series/season/episode. This authorizes a one-time scan of an explicitly selected folder, including subfolders; it does not enable background watching or disk-wide discovery.

## Decisions

- A restricted native command opens the folder picker itself; it accepts no arbitrary directory argument. Walk regular local folders, skip reparse points/junctions and inaccessible entries, refuse network roots/mapped network drives, and filter the existing media extensions. Bound each selection to 1,000 media files, 20,000 visited entries and 24 nested levels. Report skipped/truncated results; selecting a smaller subfolder can retrieve omitted files. Folder selection grants no directory-wide playback permission. Existing per-file validation still runs during import/playback.
- A pure TypeScript parser supplies editable display suggestions for explicit `S01E01` and `1x01` patterns. Preserve numeric season/episode, including gaps and season zero. Strip recognized quality/codec tags and leading bracketed release groups from suggested names. Do not guess absolute anime episode numbers, episode ranges, missing show names or external identities. Unrecognized/ambiguous rows are visibly flagged and can be manually classified/edited. Confirmation is Add selected files; nothing is imported merely by choosing a folder.
- Display `Show — S01E01` without inventing an episode subtitle. Original filenames/paths remain unchanged, preserving VLC identity and existing bookmarks. No provider metadata or network requests. Existing confirmed/manual catalog records remain protected on reimport.
- Extend import entries with optional strict `episode_number`; existing sequential/manual API requests remain compatible. Group reviewed entries by movie or series/season and send serialized chunks bounded by both 50 files and 16-KiB UTF-8 JSON. Reuse a uniquely exact-named series across chunks/seasons; duplicate series names require an explicit existing series selection. Each chunk is atomic. Show partial success, remove only acknowledged chunks from review and retain remaining rows for retry. No whole-folder atomicity claim.
- Sort imported library pages by series/title, numeric season, numeric episode, display title and asset ID. Cursor IDs resolve to the same composite ordering; a UUID comparison alone would randomly order episodes. No schema, raw event, projection policy or manual mapping rewrite.

## Evidence and limits

See [B-047 report](../planning/B047_FOLDER_IMPORT_REPORT.md). Native traversal tests use generated temporary trees. Browser review tests use mocked picker results with real authenticated API/SQLite. These do not prove native picker visual behavior or installed upgrade. Parser suggestions are syntactic, not authoritative catalog matching; broader matching remains B-070.

Windows semantics: [reparse-point operations](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-point-operations), [GetDriveTypeW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getdrivetypew).
