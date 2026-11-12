# B-045: One Windows distribution entry point

2026-10-29. User requests one EXE instead of multiple named versions. Delivered `dist/MediaMark-Setup.exe` using the existing Tauri NSIS bundler. It installs one current-user MediaMark app/Start-menu shortcut, including backend/Python internally. Product name, identifier, data root and credential namespace remain unchanged. No history/schema/secret migration or user-data inspection.

Changed: `Package-Desktop.ps1`, Tauri config, npm packaging command, `test_installer_payload.py`, running-target guard in developer-only portable staging, CI build command, installation guide, ADR-016 and planning/requirements. Existing running app/old artifacts were left alone.

Validation:

- Locked frontend/native/sidecar/NSIS build passes; setup is approximately **22.27 MiB**. Tauri downloaded/hash-verified NSIS 3.13 and utility plugin 0.5.3.
- Repeated `Package-Desktop.ps1 -SkipBuild` replaces the same output; staged/versioned installer hashes match.
- Payload integration **1 passed**: read-only 7-Zip extraction, native/backend byte comparison, Python runtime included, no user DB/remembered setup. Relocated extracted backend with Python absent from PATH reports authenticated readiness, reads synthetic 754000-ms progress, enables no automatic connector and exits on EOF.
- An initial expanded hash assertion identified Tauri's intentional three-byte `UNK` -> `NSS` marker patch. Final check allows only this exact known change; all other native/frontend bytes and backend hashes must match.
- New test Ruff/format and TypeScript/Vite pass. Other behavior suites are unchanged/historical and not rerun for this packaging slice. Remote CI remains unexecuted.
- Final artifact validation passes 243 checks / 198 local links; Git whitespace check exits 0. The distribution directory contains exactly one file, `MediaMark-Setup.exe` (23,347,987 bytes).

No installer execution, registry/shortcut writes, repair/uninstall or installed native launch was performed over the open user app. Close it, run setup, then use **MediaMark** from Start. Preinstalled WebView2 is required; general clean-machine provisioning, signing and remote CI remain open. This is one installer file, not a self-contained single-process portable application. No commit/push.
