# B-049a: Windows audio-cache restart failure

2026-11-11, v0.3.2. User screenshot shows preparation failing before media metadata loads. FR-023 / ADR-020 correction.

## Reproduced cause

AudioCompatibility wrote its 49-byte LF ownership marker using text-mode output. On Windows this produced 50 bytes with CRLF. The next process required a size of 49 before reading the marker, rejected its own cache and disabled compatibility preparation. An isolated Windows reproduction reported first_available=true and second_available=false. Both canonical/new-marker and existing-Windows-marker regression cases failed on the original code.

## Correction

Write the canonical marker as exact UTF-8 bytes. Accept only the exact known LF marker or the exact legacy CRLF form, retaining the bounded length check and link/ownership checks. Existing valid markers are accepted without rewriting them; recognized generated leftovers are cleaned under the existing lease. Unknown markers and unrelated files remain untouched. Users do not delete their cache, reimport or reconnect VLC. No event/schema/bookmark changes.

Files: backend local_media/compatibility.py; cache contract tests; generated real-VLC integration; extracted-installer integration; version manifests/lockfiles and requirement/ADR/backlog/progress/test/installation documentation. No frontend/native behavior or runtime dependency change.

## Verification

Initial regression: 2 failed, 9 passed before the fix. After correction: all 11 cache contracts pass, including four unknown-marker preservation cases; the real generated H.264/E-AC-3 conversion case also passes for first launch and a second cache lifetime with legacy Windows bytes (12 targeted cases total). Source remains byte-for-byte unchanged; completed outputs are verified H.264/AAC with expected duration and cleaned on shutdown.

Final source/package checks and artifact hash are recorded after execution below. The user's screenshot does not disclose a specific error code, so this reproduced restart defect is fixed but actual updated episode/speaker acceptance remains open. No user database/cache/credentials/media or running installation was accessed or modified. Automated tests use isolated generated media only.

## Executed release checks

PASS: 412 backend source cases, excluding native-owner activation and the installer/frozen suites while packaging; then seven fresh installer/frozen cases (16.27 seconds), totaling 419 distinct backend cases this iteration. The extracted installer starts against the exact old CRLF marker and performs actual generated E-AC-3 conversion, track validation and shutdown cleanup with system Python absent from PATH. Native-owner activation remains excluded to avoid affecting a running user instance.

PASS: the real-API codec browser scenario now starts/stops the backend, seeds the exact old Windows marker, restarts and verifies nonzero decoded audio with original-file bookmark identity. One scenario passed in 10.9 seconds. Strict TypeScript/Vite and the final browser-test typecheck pass, as do Ruff/format (80 files), 299 artifact checks/254 local links and git diff whitespace checks. Frontend unit, other browser and Rust unit/Clippy suites were not repeated because their behavior did not change; prior results remain historical. No full native/speaker/upgrade/clean-machine/remote-CI claim.

Locked v0.3.2 NSIS build passed via scripts/Package-Desktop.ps1. Canonical dist/MediaMark-Setup.exe is 23,644,175 bytes; SHA-256 `6d080a66a7e85356b309c258b8020fe0dc42a5431e6eae2125c9c4d38f3f54d7`. No installation, cache deletion, commit or push was performed. Next user check: close MediaMark, update with the same installer, reopen the affected episode and check native sound. No reconnect/reimport is required for this cache fix.

2026-11-11 user acceptance: the user confirms the updated audio/playback issue is working after v0.3.2. This closes the reported preparation/audio incident for that installed setup; it does not independently verify every codec, subtitle/PiP, full VLC handoff matrix or clean-machine installation. Next bounded work is B-044b performance measurement.
