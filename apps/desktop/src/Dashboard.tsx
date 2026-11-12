import { useState } from "react";
import type { ApiConnection, MediaRow } from "./api";
import { Icon, type IconName } from "./Icon";
import { MediaArtwork } from "./MediaArtwork";
import { useMediaFeed } from "./useMediaFeed";
import { ResumeButton } from "./ResumeButton";

export function formatPosition(value: number | null): string {
  if (value === null) return "Position unknown";
  const seconds = Math.floor(value / 1000), hours = Math.floor(seconds / 3600);
  return hours > 0 ? `${hours}:${String(Math.floor(seconds / 60) % 60).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`
    : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

type Feed = ReturnType<typeof useMediaFeed>;
type View = "home" | "history" | "progress";

function FileDetails({ row }: { row: MediaRow }) {
  return row.file_path ? <details className="file-details"><summary><Icon name="folder" /> File details</summary>
    <div><p>File: {row.file_path.split("\\").at(-1)}</p><p>Folder: {row.file_path.slice(0, row.file_path.lastIndexOf("\\") + 1)}</p><p>Path: {row.file_path}</p></div>
  </details> : <p className="file-unavailable">No file path recorded</p>;
}

function MediaCard({ row, connection }: { row: MediaRow; connection: ApiConnection }) {
  return <li className="media-card">
    <div className="card-visual"><MediaArtwork seed={row.playable_id} /><span className="source-badge">{row.source ?? (row.file_path ? "Local file" : "Saved item")}</span><span className={`state-badge${row.state === "playing" ? " live" : ""}`}>{row.state ?? (row.completed ? "Completed" : "Saved")}</span><span className="card-film-icon"><Icon name="film" /></span></div>
    <div className="card-body">
      {row.duration_ms != null && row.duration_ms > 0 && row.position_ms !== null ? <progress className="playback-progress" aria-label={`Playback position for ${row.title}`} value={Math.min(row.position_ms, row.duration_ms)} max={row.duration_ms} /> : <div className="position-rule" />}
      <h3 title={row.title}>{row.title}</h3>
      <p className="identity-label">{row.identity_status === "provisional" ? "Unmatched" : "Confirmed"}{row.source ? ` · ${row.source}` : ""}{row.state ? ` · ${row.state}` : ""}</p>
      <div className="card-position"><span><Icon name="clock" /><span>{formatPosition(row.position_ms)}</span></span><small>saved position</small></div>
      {row.active_time_ms !== undefined && <p className="active-time">Observed playing time: {formatPosition(row.active_time_ms)}</p>}
      {row.completed && <p className="completion-label"><Icon name="check" /> Completion recorded{row.current_session_completed === false ? " · New session in progress" : ""}</p>}
      <FileDetails row={row} />
      <ResumeButton connection={connection} row={row} />
    </div>
  </li>;
}

function MediaSection({ feed, kind, connection }: { feed: Feed; kind: "sessions" | "progress"; connection: ApiConnection }) {
  const title = kind === "progress" ? "Saved progress" : "Recent sessions";
  return <section className="media-section" aria-labelledby={`${kind}-title`}>
    <div className="section-heading"><div><Icon name={kind === "progress" ? "play" : "history"} /><h2 id={`${kind}-title`}>{title}</h2><span>{kind === "progress" ? "Every pause, remembered" : "Your playback trail"}</span></div><span className="section-count">{feed.page ? `${feed.page.items.length}${feed.page.next_cursor ? "+" : ""} on this page` : ""}</span></div>
    {feed.failed ? <div role="alert" className="empty-state error-state"><Icon name="connections" /><p>Unable to load {title.toLowerCase()}. Saved activity has not been changed.</p><button onClick={feed.retry}>Retry {title.toLowerCase()}</button></div>
      : !feed.page ? <div role="status" className="empty-state loading-state"><div className="loading-orbit" /><p>Loading {title.toLowerCase()}…</p></div>
        : feed.page.items.length === 0 ? <div className="empty-state"><Icon name={kind === "progress" ? "film" : "history"} /><h3>{kind === "progress" ? "No saved progress yet." : "No playback sessions yet."}</h3><p>{kind === "progress" ? "Play a local file in VLC with tracking enabled. Your place will appear here." : "As you watch and listen, your sessions will find a home here."}</p></div>
          : <ul className="media-grid">{feed.page.items.map(row => <MediaCard key={row.id ?? `${row.playable_id}:${row.device_id}`} row={row} connection={connection} />)}</ul>}
    {(feed.cursor || feed.page?.next_cursor) && <div className="pagination">{feed.cursor && <button onClick={() => feed.setCursor(null)}>First page of {title.toLowerCase()}</button>}{feed.page?.next_cursor && <button onClick={() => feed.setCursor(feed.page!.next_cursor)}>Next page of {title.toLowerCase()} <Icon name="arrow" /></button>}</div>}
  </section>;
}

function Stat({ icon, value, label }: { icon: IconName; value: string; label: string }) {
  return <div className="stat-card"><span className="stat-icon"><Icon name={icon} /></span><div><strong>{value}</strong><span>{label}</span></div></div>;
}

export function Dashboard({ connection, view = "home", onLibrary, onConnections }: {
  connection: ApiConnection | null; view?: View; onLibrary?: () => void; onConnections?: () => void;
}) {
  const progress = useMediaFeed(connection, "progress", view !== "history");
  const sessions = useMediaFeed(connection, "sessions", view !== "progress");
  const [details, setDetails] = useState(false);
  const recent = !sessions.cursor ? sessions.page?.items[0] : undefined;
  const greeting = new Date().getHours() < 12 ? "Good morning" : new Date().getHours() < 18 ? "Good afternoon" : "Good evening";
  const count = (feed: Feed) => feed.page ? String(feed.page.items.length) : "—";
  const observed = sessions.page ? formatPosition(sessions.page.items.reduce((sum, row) => sum + (row.active_time_ms ?? 0), 0)) : "—";
  return <div className="dashboard">
    <div className="page-heading"><div><p className="eyebrow">{view === "home" ? "YOUR PERSONAL MEDIA SPACE" : "YOUR LIBRARY, IN MOTION"}</p><h1>{view === "home" ? <>{greeting}<span className="greeting-dot">.</span></> : view === "history" ? "Playback history" : "Your saved progress"}</h1><p>{view === "home" ? "Good stories deserve a little continuity." : view === "history" ? "A record of the moments you spent watching and listening." : "A place for everything you paused along the way."}</p></div>{onLibrary && <button className="primary-button" onClick={onLibrary}><Icon name="library" /> Open library <Icon name="arrow" /></button>}</div>
    {!connection ? <div className="preview-notice"><Icon name="connections" /><p>Open the desktop app with its local service ready to view saved activity. Remembered VLC tracking reconnects after you opt in.</p></div> : null}
    {view === "home" && <>
      <div className="overview-strip" aria-label="Current page overview"><Stat icon="film" value={count(progress)} label="Saved items" /><Stat icon="history" value={count(sessions)} label="Sessions" /><Stat icon="clock" value={observed} label="Observed time" /><div className="overview-note"><span className="status-dot" /><span>Local activity<small>Overview of loaded pages</small></span></div></div>
      <section className="feature" aria-labelledby="feature-title"><MediaArtwork seed="mediamark-cinema" hero /><div className="feature-shade" />
        <div className="feature-content"><span className="feature-kicker"><span /> {recent ? "LAST OBSERVED" : "YOUR NEXT CHAPTER"}</span><h2 id="feature-title" title={recent?.title}>{recent?.title ?? "Press play.\nWe’ll remember."}</h2>
          <p className="feature-description">{recent ? "Your latest session is saved here, ready whenever you want to find your place again." : "The films, episodes and little discoveries. Keep them together in a space that’s entirely yours."}</p>
          {recent ? <><div className="feature-meta"><span><Icon name="clock" /> {formatPosition(recent.position_ms)} saved</span><span>{recent.source ?? "Local media"}</span><span>{recent.identity_status === "confirmed" ? "Confirmed" : "Unmatched"}</span></div><button className="primary-button" aria-expanded={details} onClick={() => setDetails(value => !value)}><Icon name="folder" /> {details ? "Hide session details" : "View session details"}</button>{connection && <ResumeButton key={recent.id} connection={connection} row={recent} />}{details && <div className="feature-details"><p>Playback state: {recent.state ?? "Unknown"}</p><FileDetails row={recent} /><p>Playback commands run only when you choose Resume in VLC.</p></div>}</>
            : onConnections && <button className="primary-button" onClick={onConnections}><Icon name="connections" /> Manage connections <Icon name="arrow" /></button>}
        </div><span className="feature-watermark">MAKE ROOM FOR<br /><strong>ONE MORE STORY.</strong></span>
      </section>
    </>}
    {connection ? <>{view !== "history" && <MediaSection feed={progress} kind="progress" connection={connection} />}{view !== "progress" && <MediaSection feed={sessions} kind="sessions" connection={connection} />}</> : <div className="preview-grid"><div><Icon name="play" /><h2>Your place, kept safe.</h2><p>Saved progress appears here as you play local media.</p></div><div><Icon name="shield" /><h2>Personal stays personal.</h2><p>No account needed. Your history stays on this device.</p></div></div>}
  </div>;
}
