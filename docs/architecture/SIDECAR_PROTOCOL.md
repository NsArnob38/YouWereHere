# Sidecar lifecycle protocol v3

Implemented by `backend/mediamark/sidecar.py` and the Rust supervisor under `apps/desktop/src-tauri/src/`. B-013 adds an explicit data root, guarded database initialization and safe storage failure codes. Readiness requires schema/storage validation before API startup. Normal startup collects no media; B-041 collection requires a separate explicit authenticated enable/password command. V1 was process-only; v2 added API readiness; both are rejected rather than silently reinterpreted. API `/api/v1`, playback schema v1 and database revision `0001` are independent versions.

## Transport and messages

Rust starts only the configured bundled executable via structured process arguments, with private piped stdin/stdout and a hidden console. No shell plugin or arbitrary frontend command surface is exposed. Rust creates separate cryptographically random 32-byte token and nonce values, each encoded as 64 lowercase hex characters. Neither is passed on argv, URL, environment or disk. The token is retained only in Python/Rust memory; the trusted main window can obtain it through the ACL-controlled `api_bootstrap` command for authenticated HTTP. It is never emitted on sidecar stdout, logged, stored in browser storage, or sent in a URL.

Each frame is one UTF-8 JSON object with a terminating newline, at most 4096 bytes including newline. Unknown fields, malformed JSON, a non-integer protocol version, unsupported versions, and malformed secret/nonce values are rejected. Python's strict version check deliberately avoids `Literal[1]` because that accepts booleans and floats in the selected Pydantic version.

Rust -> Python, exactly once after job assignment:

```json
{"protocol_version":3,"type":"bootstrap","token":"<64 lowercase hex characters>","nonce":"<64 lowercase hex characters>","origin":"http://tauri.localhost","data_dir":"<absolute local data directory>"}
```

The origin comes from the main webview's completed page-load event. Reading it during setup was too early and failed the native smoke test; bootstrap now waits for completed navigation. Only the exact release origin above or development `http://127.0.0.1:1420` is accepted; each process enables only the supplied one. A guard permits one sidecar launch per app even if page-load notifications repeat.

The data root normally comes from Tauri's application-local data resolver. An explicit `MEDIAMARK_DATA_DIR` override isolates developer/native tests and is never set globally by setup. It is a non-secret location, not a credential. Python rejects relative/network roots and validates the resolved local location before database access. The string is at most 1024 characters, and Rust rejects a serialized bootstrap larger than the 4096-byte frame limit before writing it. No file path is returned to React or on stdout.

Python -> Rust, after bootstrap validates, API startup succeeds and the bound socket is serving:

```json
{"protocol_version":3,"type":"ready","nonce":"<same nonce>","process_id":1234,"frozen":true,"port":54321}
```

The port is real: after guarded database startup, Python binds `127.0.0.1:0` once and hands the same socket to Uvicorn. There is no probe-then-rebind race. Rust rejects wrong nonce, PID mismatch, non-frozen execution, missing/zero/out-of-range port, legacy version, oversized frames or unexpected fields. The fixed base host is `127.0.0.1`. Rust allows 15 s after process creation/bootstrap for total readiness; Python's HTTP portion has a 10 s startup budget. Very large recovery/backup work may exceed the host budget and must be profiled before release; transactional rollback/retained backups protect interrupted startup. No path, SQL detail, provider data or traceback is relayed.

After validated bootstrap, storage failure can produce this terminal frame instead of readiness:

```json
{"protocol_version":3,"type":"failed","nonce":"<same nonce>","process_id":1234,"frozen":true,"error_code":"storage_unavailable"}
```

Only `storage_in_use` and `storage_unavailable` are accepted. Rust verifies version/nonce/PID/frozen status just like readiness, reaps that child and exposes a fixed actionable status. Malformed bootstrap produces no readiness/failure data. The failure frame contains no port, token or filesystem location.

Rust -> Python, normal shutdown:

```json
{"protocol_version":3,"type":"shutdown","nonce":"<same nonce>"}
```

Python compares nonce using constant-time comparison, closes HTTP and releases the database lease on valid shutdown/EOF. It emits no final frame and exits zero on clean shutdown; invalid bootstrap/shutdown or startup failure exits 2. Bootstrap EOF is invalid. Uvicorn has a 2 s request drain and 3 s join budget, followed by storage close; Rust's 5 s fallback terminates only the owned job and reaps the child. A busy shutdown can reach that fallback; SQLite recovery is tested separately. Abrupt owner death also closes the listener and OS database lease.

## Windows ownership

A non-inheritable unnamed Job Object has `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. The child is assigned before bootstrap credentials are written, so it cannot begin service work before ownership is established. Python starts one HTTP thread after bootstrap and no worker processes. The narrow pre-assignment spawn interval is not suspended-process creation: if the owner disappears there, closed stdin causes the waiting child to exit. Starting workers before assignment is prohibited; revisit suspended/native creation if process topology changes.

Normal exit sends the private shutdown frame. Forced shutdown terminates the job, including any owned descendants. If the Rust owner is killed abruptly, Windows closes its only job handle and removes the child tree. Cleanup uses handles/PIDs from the actual spawn, never image-name-based mass termination. Tests keep an unrelated process alive while supervised cleanup occurs. Reader threads limit frame size and are joined after readiness or after forced cleanup on startup failure.

## Native presentation and permissions

`sidecar_status` returns only `{phase, error_code}`. `api_bootstrap` returns the memory-only `{base_url, token}` only when ready/alive and not shutting down. ACLs limit both to the local main window, with no remote, shell, filesystem or spawn capability. CSP permits local assets/IPC and dynamic HTTP ports only on `127.0.0.1`; development adds exact Vite WebSocket/inline injection. Ready now requires both API and storage readiness JSON. Requests have a 1.5 s abort timeout; credentials are not persisted. Storage-in-use and recovery statuses are distinct. Browser preview never bootstraps native access. Full single-instance window activation/retry remains B-018; database ownership already prevents concurrent collectors on one root.

## Packaging layout and limits

PyInstaller `--onedir --console` includes Python, Pydantic, FastAPI/Uvicorn, SQLAlchemy/Alembic and migration resources. Explicit hidden imports include SQLite's SQLAlchemy driver and the selected Uvicorn modules; raw migration Python/SQL files are staged for Alembic's runtime loader. The target-suffixed sidecar is in Tauri `externalBin`, beside `_internal/`. Debug uses source staging; release uses Tauri resources independently of working directory. No database or backup is bundled into the application.

Source/frozen tests now prove storage initialization and committed-data preservation across restarts, in addition to HTTP and closure. Native smoke uses an isolated root, checks the lease while listening, then reopens after abrupt owner exit. These remain **developer-machine evidence**, not clean-VM or rendered IPC/CORS/window-close proof. Installer/signing and clean-machine distribution remain open. See [storage](STORAGE.md), [API security](API_SECURITY.md) and [B-013 evidence](../planning/B013_STORAGE_REPORT.md).

Primary design sources: [Tauri sidecars](https://v2.tauri.app/develop/sidecar/), [resource mapping](https://v2.tauri.app/develop/resources/), [application command ACLs](https://v2.tauri.app/security/capabilities/), [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).
