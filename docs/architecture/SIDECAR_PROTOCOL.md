# Sidecar lifecycle protocol v2

Implemented by `backend/mediamark/sidecar.py` and the Rust supervisor under `apps/desktop/src-tauri/src/`. B-012 extends the B-011 process probe with a real authenticated HTTP service. Readiness means the API lifespan and loopback listener have started; storage remains explicitly `not_configured` until B-013. No media data is collected. Protocol v1 was a process-only spike and is now rejected, rather than silently reinterpreted. API `/api/v1` and playback schema v1 are separate versions and remain unchanged.

## Transport and messages

Rust starts only the configured bundled executable via structured process arguments, with private piped stdin/stdout and a hidden console. No shell plugin or arbitrary frontend command surface is exposed. Rust creates separate cryptographically random 32-byte token and nonce values, each encoded as 64 lowercase hex characters. Neither is passed on argv, URL, environment or disk. The token is retained only in Python/Rust memory; the trusted main window can obtain it through the ACL-controlled `api_bootstrap` command for authenticated HTTP. It is never emitted on sidecar stdout, logged, stored in browser storage, or sent in a URL.

Each frame is one UTF-8 JSON object with a terminating newline, at most 4096 bytes including newline. Unknown fields, malformed JSON, a non-integer protocol version, unsupported versions, and malformed secret/nonce values are rejected. Python's strict version check deliberately avoids `Literal[1]` because that accepts booleans and floats in the selected Pydantic version.

Rust -> Python, exactly once after job assignment:

```json
{"protocol_version":2,"type":"bootstrap","token":"<64 lowercase hex characters>","nonce":"<64 lowercase hex characters>","origin":"http://tauri.localhost"}
```

The origin comes from the main webview's completed page-load event. Reading it during setup was too early and failed the native smoke test; bootstrap now waits for completed navigation. Only the exact release origin above or development `http://127.0.0.1:1420` is accepted; each process enables only the supplied one. A guard permits one sidecar launch per app even if page-load notifications repeat.

Python -> Rust, after bootstrap validates, API startup succeeds and the bound socket is serving:

```json
{"protocol_version":2,"type":"ready","nonce":"<same nonce>","process_id":1234,"frozen":true,"port":54321}
```

The port is real: Python binds `127.0.0.1:0` once and hands that same socket to Uvicorn. There is no probe-then-rebind race. Rust rejects wrong nonce, PID mismatch, non-frozen execution, missing/zero/out-of-range port, legacy version, oversized frames or unexpected fields. Rust constructs the base URL using fixed `127.0.0.1`, never a child-supplied hostname. The startup budget is 15 seconds for readiness after process creation/bootstrap, within which Python allows 10 seconds for HTTP startup. The small bootstrap fits the initially empty private pipe. Failed readiness terminates/reaps the owned process and reports a sanitized code. No provider data or traceback is relayed. OS spawn itself is subject to scheduling; the timeout does not claim to interrupt a blocked OS spawn syscall.

Rust -> Python, normal shutdown:

```json
{"protocol_version":2,"type":"shutdown","nonce":"<same nonce>"}
```

Python compares nonce using constant-time comparison and closes the HTTP service on valid shutdown or EOF after valid bootstrap. It emits no final frame and exits zero after clean shutdown. Invalid bootstrap/shutdown or startup failure exits with code 2 without echoing input. Bootstrap EOF is invalid, not readiness. Uvicorn has a 2 s graceful-request drain and a 3 s thread-join budget; Rust waits at most 5 s after sending shutdown, then terminates its own job and reaps the child. Abrupt owner death also closes the job and listener.

## Windows ownership

A non-inheritable unnamed Job Object has `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. The child is assigned before bootstrap credentials are written, so it cannot begin service work before ownership is established. Python starts one HTTP thread after bootstrap and no worker processes. The narrow pre-assignment spawn interval is not suspended-process creation: if the owner disappears there, closed stdin causes the waiting child to exit. Starting workers before assignment is prohibited; revisit suspended/native creation if process topology changes.

Normal exit sends the private shutdown frame. Forced shutdown terminates the job, including any owned descendants. If the Rust owner is killed abruptly, Windows closes its only job handle and removes the child tree. Cleanup uses handles/PIDs from the actual spawn, never image-name-based mass termination. Tests keep an unrelated process alive while supervised cleanup occurs. Reader threads limit frame size and are joined after readiness or after forced cleanup on startup failure.

## Native presentation and permissions

`sidecar_status` returns only `{phase, error_code}`. `api_bootstrap` returns the memory-only `{base_url, token}` only when the owned process is ready/alive and shutdown has not begun. `AppManifest::commands` applies ACL checks to both. The local `main` window alone has these permissions; no remote origin, shell, filesystem or process-spawn capability is granted. CSP permits local assets, IPC and HTTP to `127.0.0.1` on dynamic ports; development additionally permits the exact Vite WebSocket/inline injection. The frontend validates the destination, sends a bearer credential without cookies or redirects, and shows Ready only after `/api/v1/ready` succeeds. Its 1.5 s requests are aborted on unmount; credentials are not persisted. Browser preview never requests native bootstrap. Automatic restart and single-instance enforcement remain B-018.

## Packaging layout and limits

PyInstaller `--onedir --console` now includes Python 3.14, Pydantic, FastAPI and Uvicorn. Explicit hidden imports cover Uvicorn's selected asyncio/h11/lifespan modules. Its console is hidden by Rust while private streams remain available. The target-suffixed artifact is declared in Tauri `externalBin`; Tauri stages `mediamark-sidecar.exe` beside `_internal/`. Debug mode uses the source staging path; release uses Tauri's resource directory independently of working directory. The portable stage preserves that layout in a path containing spaces.

Source/frozen live HTTP tests prove local API/authentication and listener closure. The native portable smoke confirms one loopback listener, exact observed release-origin policy, authentication denial and abrupt-owner cleanup with Python absent from PATH. These are **not clean-VM evidence**; installed OS/runtime components remain available. Rendered native IPC/CORS behavior and normal window-close interaction are still unverified. Installer/signing, clean-machine distribution, database readiness and future SQLAlchemy/Alembic dependency closure remain open. See [API security](API_SECURITY.md) and [B-012 evidence](../planning/B012_API_REPORT.md).

Primary design sources: [Tauri sidecars](https://v2.tauri.app/develop/sidecar/), [resource mapping](https://v2.tauri.app/develop/resources/), [application command ACLs](https://v2.tauri.app/security/capabilities/), [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).
