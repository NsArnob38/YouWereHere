# ADR-001: Local-first modular monolith

Date: 2026-10-27. Status: accepted for design; packaging validation pending.

Context: A single-user offline desktop app needs durable history and independent providers. A cloud-first backend would violate offline/privacy constraints; microservices add deployment and transaction complexity.

Decision: Tauri 2 supervises one Python FastAPI backend; React/TypeScript uses authenticated loopback HTTP. SQLAlchemy/Alembic and SQLite provide local storage. Domain/application modules use dependency inversion; adapters implement ports. Rust owns process management and private bootstrap. Default collection ends when the app exits. External sources are individually opt-in.

Consequences: Simple atomic transactions and offline tests. Two runtimes require explicit startup/shutdown, origin and token design. Python release bundling is an early spike, not an assumed solution; compare a frozen sidecar (initial candidate: PyInstaller) with bundled interpreter if necessary. No release promise until a clean Windows VM passes. SQLite supports one local user, not shared network storage or a sync server.
