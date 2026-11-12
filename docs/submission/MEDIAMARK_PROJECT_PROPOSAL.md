# MediaMark Project Proposal

**A Local First Personal Media Operating System**

Submitted by: Nazmus Sadat Arnob

Student ID: 2321082

Individual project

Course: CSE327

Section: 5

Faculty: IqN

Submission date: 12 November 2026


## 1 Project overview

MediaMark is proposed as a local-first personal media operating system that brings media organization, playback history and saved progress into one private workspace. It will help a person remember what they watched or listened to, find the correct episode or file, and continue from the right position across supported players and platforms. The complete project combines a desktop library and local player with independent connectors for external media sources, optional catalog enrichment, personal notes, analytics and controlled synchronization. The desktop application will remain useful without an account, internet connection or artificial intelligence service.

The problem addressed by MediaMark is fragmentation. A person may keep films and shows in local folders, play them in VLC, watch videos in a browser and listen through a separate music application. Each environment represents titles, sessions and progress differently. Local filenames may contain release groups and encoding details instead of clear episode information, and a position saved by one player may be difficult to use elsewhere. A watch list alone does not preserve the history of pauses, seeks, interruptions and rewatches. MediaMark will provide a consistent personal record while keeping the user in control of how that record is collected and corrected.

The proposed workflow begins with explicit permission. The user will import selected local files or folders, review suggested titles and episode numbers, and enable a supported connector when needed. MediaMark will observe actual playback state and convert it into a common event format. Each accepted observation will be stored locally, and the system will derive a session history and a bookmark for the individual playable item. The library will group episodes under their parent show and sort seasons and episode numbers numerically. A user will be able to search the library, inspect their history and request playback or a verified resume action.

Media identity will be treated as a separate problem from playback observation. MediaMark will retain an unmatched file as a provisional item instead of inventing a confident match. Filename parsing and metadata searches will suggest possible identities, but ambiguous results will require confirmation. A manual correction will preserve the original observations and rebuild the affected views. This approach allows media organization to improve over time without destroying the evidence that explains a saved position or session. The same exact local file on the same device may share a bookmark across the in-app player and VLC; a renamed or copied file will not silently become the same asset.

The broader vision includes an explicitly authorized YouTube browser extension, optional music and media-server adapters, and an Android companion. Metadata providers may enrich titles and relationships, while local notes and a media graph may help users rediscover related works. Optional continuity features will use only authorized, episode-bounded evidence for recaps and must avoid revealing later content. Private device synchronization will be designed around offline queues and explicit conflict handling. These extensions will be delivered incrementally so that provider availability, operating-system restrictions or an unavailable cloud service cannot make the core local library unusable.

The expected outcome is a maintainable personal media system that preserves trustworthy playback records and makes a mixed media collection easier to navigate. The project will demonstrate software engineering through a modular architecture, requirements traceability, normalized data modeling, secure integration boundaries, automated tests and staged acceptance criteria. Its value will come from reliable personal continuity and user-controlled organization, with external enrichment added only where it can operate within clear technical and privacy constraints.


## 2 Users scope and functional requirements

The primary user is an individual who watches or listens across local files and online services, particularly someone managing episodic shows, anime, films and music. The user also performs administration: enabling sources, reviewing matches, choosing backup locations and authorizing devices. External players, browser tabs, metadata providers and an optional private sync service are supporting actors rather than administrators.

The core scope is a private Windows desktop application with a local catalog, file references, in-app playback, VLC observation, history and resume. The complete project also specifies separately enabled extensions. Each source must have its own adapter and acceptance tests; permission to use one source never enables another.

| ID | Capability | Proposed behavior |
| --- | --- | --- |
| F01 | Library and imports | Select local files/folders; review cleaned labels; organize shows, seasons and episodes without renaming originals. |
| F02 | Playback tracking | Observe supported source state, position, duration and file changes after explicit opt-in. |
| F03 | Progress and history | Persist immutable observations; derive per-item bookmarks, sessions, active time and rewatch history. |
| F04 | Local playback | Play compatible imported media with seek, speed, volume, fullscreen, local captions and episode navigation. |
| F05 | Resume and handoff | Save/pause before switching; validate the selected asset and verify supported VLC seek/resume actions. |
| F06 | Identity confirmation | Retain provisional items; suggest matches; preserve confirmed/manual choices and revision history. |
| F07 | Dashboard and search | Browse title cards, ordered episodes, source diagnostics, saved progress and session history. |
| F08 | Data management | Provide verified backup, export and user-directed privacy controls with safe recovery procedures. |
| F09 | Browser observation | Use a paired extension for authorized YouTube playback; handle navigation, ads and multiple tabs conservatively. |
| F10 | Metadata enrichment | Optionally cache provider metadata, external IDs and artwork with attribution and failure handling. |
| F11 | Additional sources | Evaluate Spotify, media servers and Android independently against available permissions and capabilities. |
| F12 | Notes and continuity | Attach local notes to media/time positions; optional recaps use authorized evidence and episode boundaries. |
| F13 | Insights and discovery | Compute explainable personal statistics and relationships from recorded data and confirmed catalog links. |
| F14 | Private synchronization | Optionally pair devices; queue offline changes; detect conflicts and synchronize with user authorization. |


## 3 Nonfunctional requirements

These specifications are design and acceptance targets for the proposed system. They define how the product should behave and will be evaluated through tests and documented reference environments.

| ID | Quality attribute | Technical specification and acceptance |
| --- | --- | --- |
| N01 | Offline operation | Core import, catalog, playback history and progress work without internet, a provider account or an AI service. |
| N02 | Privacy | No telemetry or history transmission by default. Collection and external enrichment/sync require explicit consent. |
| N03 | Local security | Bind HTTP to loopback only; authenticate reads/writes; enforce Host/Origin allowlists, scoped tokens and narrow CORS. |
| N04 | Secret handling | Persist integration secrets in OS credential storage. Omit tokens, private paths and event bodies from normal logs. |
| N05 | Data integrity | Insert events and projections atomically; enforce foreign keys, event/sequence uniqueness and deterministic replay. |
| N06 | Recovery | Preserve committed progress through restart. Use versioned migrations, verified backups and restore to a new validated copy. |
| N07 | Performance | Target warm writes at p95 <=100 ms at 5 observations/s with 100k events; history/progress queries p95 <=250 ms on a specified machine. |
| N08 | Responsiveness | Target observed VLC changes visible within 5 s at default polling. Bound queues, retries, timeouts and owned processing. |
| N09 | Accessibility | Provide keyboard navigation, visible focus and labels; target normal-text contrast >=4.5:1 and usable layouts with long titles. |
| N10 | Maintainability | Keep domain rules independent of HTTP, ORM and platforms. Inject storage, clocks, identifiers and transports through typed boundaries. |
| N11 | Testability | Use unit, contract, API, migration, replay, UI and real-integration tests; distinguish simulation from native acceptance. |
| N12 | Distribution | Provide one Windows installer with bundled backend runtime; preserve user data outside installation files and stable app identity. |

### Resource and platform constraints

Media decoding depends on the desktop runtime and available codecs. Bounded local compatibility preparation may be used for selected formats, while VLC remains an explicit fallback. Provider permissions, quotas and operating-system background limits must be reviewed for each integration. The proposal does not assume that all third-party history or every media format can be accessed.


## 4 System architecture and technology

The system will use a modular monolith: one desktop shell, one owned local backend process and one SQLite database. Modules communicate through typed application boundaries. Connectors observe external sources; the ingestion service validates events; pure projection rules derive history and progress; repositories handle persistence. Optional remote services will remain outside the offline core.

Figure 1. Proposed processing flow and integration boundaries. Storage adapters implement application ports; the domain does not depend on ORM or platform code.

```mermaid
flowchart TB
UI["Tauri 2 and React desktop"] -->|Authenticated loopback HTTP|APP["FastAPI application services"]
SOURCES["Independent VLC local player and browser adapters"] --> APP
APP --> DOMAIN["Pure domain and projection rules"]
DOMAIN --> PORTS["Typed repository and Unit of Work ports"]
SQL["SQLAlchemy and SQLite adapters"] -. implement .-> PORTS
OPTIONAL["Optional metadata continuity analytics and sync"] -.-> APP

```

| Layer | Technology and responsibility |
| --- | --- |
| Desktop | Tauri 2 hosts React, TypeScript, Vite and Tailwind; restrict native file access to explicitly selected assets. |
| Application API | Python 3.12+ with FastAPI and Pydantic validates transport data and coordinates use cases over authenticated loopback HTTP. |
| Persistence | SQLAlchemy 2 and Alembic manage SQLite transactions, constraints and schema upgrades; WAL supports local operation. |
| Extensions | Manifest V3/TypeScript for browser observation; Kotlin/Compose/Room/WorkManager for Android; optional FastAPI/PostgreSQL sync service. |

SOLID principles guide the boundaries: each module has one cohesive purpose, integrations extend adapter contracts, and application services depend on protocols rather than platform implementations. The domain will contain framework-free value objects and deterministic rules. A failed connector must not prevent catalog/history access.


## 5 Entity relationship diagram for the catalog

Figure 2. Catalog and source identity view. PK denotes primary key, FK foreign key, UK unique key and ? an optional value. Cardinalities are shown at relationship ends.

```mermaid
erDiagram
MediaItem o|--o{ PlayableItem : canonical_work
MediaItem o|--o{ PlayableItem : parent_series
MediaItem ||--o{ ExternalIdentifier : identifies
PlayableItem ||--o{ SourceAsset : represented_by
Device ||--o{ ConnectorInstance : configures
Device ||--o{ SourceAsset : owns
ConnectorInstance ||--o{ SourceAsset : observes
SourceAsset ||--o{ ManualMatch : confirmed_by
PlayableItem ||--o{ ManualMatch : selected_target
PlayableItem o|--o{ ManualMatch : previous_target
MediaItem {
  UUID id PK
  string canonical_title
  string kind
}
PlayableItem {
  UUID id PK
  UUID media_id FK
  UUID parent_media_id FK
  int season_number
  int episode_number
  string identity_status
}
SourceAsset {
  UUID id PK
  UUID playable_id FK
  UUID device_id FK
  UUID connector_id FK
  string source_key
  string file_path
}
ExternalIdentifier {
  UUID id PK
  UUID media_id FK
  string provider
  string provider_id
  string scope
}
Device {
  UUID id PK
  string platform
}
ConnectorInstance {
  UUID id PK
  UUID device_id FK
  string source
  bool enabled
}
ManualMatch {
  UUID id PK
  UUID asset_id FK
  UUID target_playable_id FK
  UUID previous_target_id FK
  int revision
}

```

MediaItem represents a canonical work or series; PlayableItem represents the unit that can actually be watched or heard. The optional media_id identifies the work and parent_media_id identifies a parent series, so movie and episode bookmarks are never stored at a shared series-level timestamp. These are distinct optional relationships even when the diagram combines their route for readability.

SourceAsset represents a provider/device-specific file or identifier. Connector and device bindings distinguish observations from different integrations. ManualMatch records versioned identity decisions, including the previous target; the diagram shows the selected target relationship. ExternalIdentifier separates provider IDs from internal UUIDs and enforces provider/item/scope uniqueness.


## 6 Entity relationship diagram for playback

Figure 3. Playback evidence and derived state view. SourceAsset, PlayableItem and Device are the same entities as Figure 2; their boxes are repeated to connect the two views.

```mermaid
erDiagram
SourceAsset ||--o{ PlaybackSession : observed_in
PlaybackSession ||--o{ PlaybackEvent : contains
PlaybackSession ||--o| SessionRecovery : interrupted_by
PlayableItem ||--o{ MediaProgress : has
Device ||--o{ MediaProgress : scopes
PlaybackSession ||--o{ MediaProgress : latest_session
PlaybackSession {
 UUID id PK
 UUID asset_id FK
 UUID device_id FK
 UUID connector_id FK
 int first_ingest_ordinal
 string state
 int position_ms
 int active_time_ms
}
PlaybackEvent {
 int ingest_ordinal PK
 UUID event_id UK
 UUID session_id FK
 int sequence
 string payload
 string hash
 string received_at
}
MediaProgress {
 UUID playable_id PK,FK
 UUID device_id PK,FK
 UUID last_session_id FK
 int position_ms
 bool completed
 bool current_session_completed
 string updated_at
}
SessionRecovery {
 UUID session_id PK,FK
 int through_sequence
 string recovered_at
}
ProjectionMetadata {
 string policy_name PK
 int policy_version
 string status
}

```

A session contains ordered observations for one source asset and observation epoch. PlaybackEvent has a unique event UUID, a unique session/sequence pair, canonical payload and content hash. MediaProgress uses the composite key playable_id + device_id and points to the session that supplied its bookmark. SessionRecovery records an interrupted prefix without inventing playback events; ProjectionMetadata identifies the reduction policy.

Foreign keys will enforce source/session/device consistency. Events remain immutable; progress and sessions are derived and rebuildable. Completion history is separate from whether the latest session completed. Notes, authorized story facts, media relationships and synchronization queues are extension entities and will receive their own migrations and constraints when those modules are designed.


## 7 Use case model

Figure 4. UML use case diagram. Players provide observations and accept supported explicit controls. Metadata providers support enrichment; optional services require separate consent.

```mermaid
flowchart LR
U["User"]
P["External player"]
M["Metadata provider"]
subgraph MediaMark
A([Enable or pause a source])
B([Import and organize media])
C([Track playback])
D([Browse library and history])
E([Play or resume an item])
F([Confirm media identity])
G([Enrich metadata])
H([Review notes and insights])
I([Sync authorized devices])
end
U --- A & B & C & D & E & F & G & H & I
P --- C & E
M --- G

```

### UC01 Track playback and preserve progress

Precondition: the user enabled a supported connector. The adapter reads actual playback state, normalizes an observation and submits it to ingestion. The system validates scope and ordering, commits the event and projections, then displays saved progress. On outage it reports unavailable state, retains the last committed bookmark and credits no unobserved playing time.

### UC02 Find an episode and continue watching

The user opens a show, selects a season and chooses a playable item. MediaMark validates the selected local source and restores its bookmark. A player switch saves and pauses the current actor first. Missing files or uncertain controls produce a recoverable error; a command acknowledgement alone is not treated as successful playback.


## 8 Class diagram and module responsibilities

Figure 5. Proposed application class model with interface realization, service dependencies and immutable domain values.

```mermaid
classDiagram
class PlaybackConnector {
 <<interface>>
 observe()
 status()
 stop()
}
class PlaybackRepository {
 <<interface>>
 find()
 append()
 events()
 saveProjection()
}
class UnitOfWork {
 <<interface>>
 commit()
 rollback()
}
class IntakeService {
 accept(event, scope)
 validateAndCommit()
}
class ProjectionReducer {
 reduce(events, policy) SessionProjection
}
VLCAdapter ..|> PlaybackConnector
YouTubeAdapter ..|> PlaybackConnector
SQLiteRepository ..|> PlaybackRepository
SQLAlchemyUnitOfWork ..|> UnitOfWork
PlaybackConnector --> PlaybackEvent : emits
VLCAdapter --> IntakeService : submits
YouTubeAdapter --> IntakeService : submits
IntakeService --> UnitOfWork
IntakeService --> ProjectionReducer
UnitOfWork --> PlaybackRepository
ProjectionReducer --> SessionProjection : produces

```

PlaybackConnector abstracts observation so that VLC, local playback and browser adapters do not define domain policy. IntakeService depends on a UnitOfWork and a pure reducer; it does not issue player commands. PlaybackRepository isolates event/query persistence, and the SQLAlchemy implementation owns the transaction. Immutable PlaybackEvent and SessionProjection values cross those boundaries.

The solid reducer-to-projection route denotes a produced value rather than inheritance. Catalog services will own reviewed imports and identity corrections; metadata and continuity services will use separate provider protocols. A composition root selects concrete adapters and injects clocks, identifiers and transports, allowing isolated tests without a player or GUI.


## 9 Sequence diagram for durable playback tracking

Figure 6. Successful observation and dashboard sequence. In-app playback enters through the same ingestion boundary without polling an external player.

```mermaid
sequenceDiagram
participant P as Player
participant C as Connector
participant A as Local API
participant I as Intake
participant D as SQLite
participant U as Dashboard
C->>P: Read player state
P-->>C: File and position
C->>A: Normalized event and scoped credential
A->>I: Validate request
rect rgb(245,245,245)
I->>D: BEGIN and check ID and sequence
D-->>I: New observation
I->>D: Append event and save projections
I->>D: COMMIT
end
I-->>A: Durable receipt
A-->>C: Acknowledged
U->>A: Authenticated progress query
A-->>U: Saved position and session state

```

The API checks authentication, scope and schema before a write. Within one transaction, intake checks event identity and sequence, appends evidence, derives session/progress and commits. Only then is the receipt returned. An identical retry returns the prior receipt without inserting another event; a conflicting retry is rejected. The dashboard reads committed state independently.

If validation, projection or commit fails, the transaction rolls back. The connector retains the same pending identifier/body for a retry. On restart, the system marks open observation prefixes interrupted and starts a fresh epoch after reconnecting; it does not add downtime to observed active time.


## 10 Playback contract and operational rules

### Versioned normalized event

```json
{
  "schema_version": 1,
  "event_id": "82d925aa-9084-4283-8f9e-32b240b1cc0a",
  "session_id": "9964ab5b-a043-4920-9ddc-8f6840292eef",
  "device_id": "a01b4b9a-a71b-4caa-a69a-f0aa54d08646",
  "connector_instance_id": "69775a1e-24ac-4700-8be3-6708be05e94d",
  "source": "vlc",
  "source_item_key": "synthetic-local-asset-key",
  "sequence": 12,
  "event_type": "pause",
  "occurred_at": "2026-11-12T10:15:00.000Z",
  "observed_monotonic_ms": 12000,
  "position_ms": 754000,
  "duration_ms": 1440000,
  "playback_rate": 1.0,
  "observed_state": "paused",
  "reason": "observed"
}
```

UTC timestamps record when evidence occurred and was received; a monotonic observation clock supports elapsed-time calculations. Positions are integer milliseconds. Raw events omit private file paths and titles; those belong in source/catalog metadata. Strict validation rejects unknown versions, coercion, duplicate JSON keys and conflicting identifiers.

| Rule | Specified behavior |
| --- | --- |
| Ordering | Reduce by session sequence, with explicit conflicts and gap diagnostics. Canonicalize parsed event values before hashing. |
| Progress | Use the latest activated known-position session for that playable/device, not the greatest position or wall-clock timestamp. |
| Active time | Credit only fresh adjacent playing evidence with plausible position/rate change. Paused, missing and disconnected intervals add no time. |
| Completion | Require credible natural-end evidence. Stop, a manual seek to the end or an unknown duration alone does not imply completion. |
| Resume | Resolve a saved selected asset; validate file identity; save/close current evidence; seek and verify supported player state before reporting success. |


## 11 Complete scope and incremental delivery

Development will proceed through dependency-based increments that cover the complete MediaMark concept. Each increment must remain usable and testable before broader collection is introduced.

| Stage | Proposed deliverables | Acceptance focus |
| --- | --- | --- |
| 1 Foundation | SRS, diagrams, strict event contract, SQLite schema, secure API and desktop shell. | Offline startup, migration, atomicity and simulation tests. |
| 2 Local media | Catalog/import review, filename parsing, local player, VLC observation, dashboard and resume. | Real source tracking, saved offsets, restart and same-file handoff. |
| 3 Browser and identity | Paired YouTube extension, tab/session handling, reviewed metadata matches and cache. | Navigation/ad/multi-tab contracts; no uncertain automatic identities. |
| 4 More sources | Permitted music/media-server adapters and Android companion. | Independent permissions, failure modes and OS restrictions. |
| 5 Device continuity | Optional private sync, device pairing, offline queue and conflict resolution. | Retry/idempotency, isolation and conflict/recovery tests. |
| 6 Personal knowledge | Position-linked notes, authorized continuity recaps, relationships and personal insights. | Episode boundaries, evidence citations and explainable statistics. |
| 7 Release quality | Accessibility, performance, packaging, privacy controls and recovery documentation. | Reference-machine targets, clean install/upgrade and representative codec matrix. |

### Extension architecture

Metadata will enrich the catalog through cached provider adapters; it will never be a prerequisite for saving a local bookmark. Browser observation will use a paired extension and restricted credentials. Android will maintain its own local queue and synchronize only when authorized. A sync service will require separate device authentication, change cursors and deterministic conflict rules; local operation continues during a network outage.

Continuity will retrieve only authorized material up to the selected episode or position before generating an optional recap. Later-episode content must be excluded before it reaches a model. Analytics will derive metrics from recorded observations, and the media graph will distinguish confirmed relationships from suggestions. No provider is assumed to supply scripts, reliable private history or unrestricted playback access.


## 12 Validation feasibility and project repository

### Testing and acceptance approach

| Level | Proposed verification |
| --- | --- |
| Unit and contract | Pure reducer, parser, matching confidence, event validation, canonical hashes and adapter normalization using synthetic fixtures. |
| Database and API | Constraints, concurrent retries, atomic rollback, scoped access, malicious origins, migration/backup/recovery and replay equivalence. |
| User interface | Loading/error/empty states, keyboard use, numerical episode ordering, save-before-switch and canceled asynchronous actions. |
| Integration and system | Real permitted VLC/browser behavior, generated codec fixtures, process ownership, interrupted lifecycle and offline restart. |
| Performance and release | Normal and long-session profiles, 100k-event measurements, bounded queues/cache/logs, clean install/upgrade and native output checks. |

### Principal risks and mitigations

Integration access: third-party APIs, permissions and page structures may change. Each adapter will state its supported behavior and fail independently. Codec variability: representative formats must be tested in the native runtime; fallback or bounded preparation must preserve original files and bookmarks. Identity uncertainty: suggestions require review when confidence is insufficient, and manual decisions must survive enrichment.

Growth and reliability: long-session reduction and query costs require measurement; acceleration must preserve replay equivalence and use reviewed migrations if persistent state is introduced. Privacy and security: local history, paths and credentials require least-privilege handling, redacted diagnostics and explicit disclosure controls. Scope: the individual project will prioritize the local vertical slice and add extensions only after their quality gates are met.

### Expected deliverables

The project will produce the desktop application and installer, versioned API/event contracts, database migrations, adapter modules, automated test suites, SRS and design diagrams, and user/developer documentation. The primary academic outcome is an engineered, extensible solution whose core tracking and recovery behavior can be demonstrated without cloud dependencies.

### GitHub repository

https://github.com/NsArnob38/YouWereHere
