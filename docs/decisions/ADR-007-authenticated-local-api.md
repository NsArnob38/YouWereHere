# ADR-007: Authenticated ephemeral loopback API

Date: 2026-10-27. Status: implemented locally for B-012; storage and distribution gates remain open.

Context: Process-only readiness does not prove a usable backend. A fixed port invites conflicts, CORS does not authenticate callers, early webview URL reads may precede navigation, and default validation/access logs can expose private values.

Decision: Bind one exclusive IPv4 loopback socket to port zero, pass it to a single Uvicorn thread, and acknowledge readiness only after lifespan/listener startup. Upgrade the incompatible private bootstrap to protocol v2, with exact observed Origin and real port; reject v1. Retain REST `/api/v1`. Wait for main webview page-load completion to derive its Origin and guard duplicate starts. Use a memory-only scoped bearer credential, exact Host/Origin/client checks, narrow preflight, bounded body/header/rate limits, sanitized errors and disabled access logs. Permit only the trusted main window to obtain API bootstrap credentials. Its client shows Ready after authenticated HTTP, not process acknowledgement alone.

Consequences: Clean native/frozen process tests can verify API behavior without a global Python installation on PATH. Dynamic loopback ports require a loopback-only wildcard-port CSP grant; credentials and per-process Host/Origin checks remain authoritative. A public minimal health endpoint exposes no private state. Readiness explicitly says storage is not configured; B-013 must provide real storage/migration readiness. Future writes need explicit write scopes. Clean-VM, visual IPC/CORS, normal window-close and installer/signing gates remain open; no data model or event ingestion is implemented here.

Details: [API security contract](../architecture/API_SECURITY.md), [sidecar protocol](../architecture/SIDECAR_PROTOCOL.md), [validation record](../planning/B012_API_REPORT.md).
