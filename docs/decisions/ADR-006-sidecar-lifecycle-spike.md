# ADR-006: Frozen directory sidecar and private owned lifecycle

Date: 2026-10-27. Status: implemented locally; clean-machine distribution proof pending.

Context: Tauri must not assume Python is installed, leak a localhost credential via argv, or leave a collector running after owner exit. Full API/storage readiness is later work, so the packaging probe needs an explicit narrower meaning of ready.

Decision: Freeze a minimal Pydantic-validated Python stdio process with PyInstaller directory mode. Bundle its runtime through Tauri's external binary/resource configuration. Rust generates the future runtime credential and a separate nonce, bootstraps over private pipes, and validates a bounded versioned readiness frame. Rust owns the child through a Windows kill-on-close Job Object; normal shutdown uses the private pipe with a 5 s fallback, startup readiness has a 15 s timeout. Use Rust's structured process API rather than granting a JavaScript shell plugin. Expose only sanitized status through an explicitly ACL-controlled Tauri command. See the [protocol](../architecture/SIDECAR_PROTOCOL.md).

Consequences: Local release resource relocation and process ownership can be tested before API implementation. Directory mode avoids one-file extraction and makes Python/runtime DLL inclusion explicit, at the cost of a multi-file distribution. A readiness acknowledgement is not yet database/API health; do not populate a fake port. Clean-VM and visual UI/normal-window-close evidence remain required and must not be inferred from a successful local subprocess test. Future FastAPI packaging must repeat dependency-closure tests after those modules are imported. Installer/signing and single-instance behavior remain later gates.
