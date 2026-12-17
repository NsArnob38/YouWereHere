import type { ApiConnection, MediaRow } from "./api";
import { Icon } from "./Icon";
import { MediaArtwork } from "./MediaArtwork";
import { ResumeButton } from "./ResumeButton";
import { MediaThumbnail } from "./MediaThumbnail";

export function formatPosition(value: number | null): string {
  if (value === null) return "Position unknown";
  const seconds = Math.floor(value / 1000), hours = Math.floor(seconds / 3600);
  return hours > 0 ? `${hours}:${String(Math.floor(seconds / 60) % 60).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`
    : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function mediaTitle(row: MediaRow) {
  return row.source === "youtube" && row.identity_status === "provisional" && row.title === "Unmatched media"
    ? "YouTube video" : row.title;
}

export function FileDetails({ row }: { row: MediaRow }) {
  if (row.source === "youtube") return null;
  return row.file_path ? <details className="file-details"><summary><Icon name="folder" /> File details</summary>
    <div><p>File: {row.file_path.split("\\").at(-1)}</p><p>Folder: {row.file_path.slice(0, row.file_path.lastIndexOf("\\") + 1)}</p><p>Path: {row.file_path}</p></div>
  </details> : <p className="file-unavailable">No file path recorded</p>;
}

export type HistoryPlayer = {
  play: (session: string) => void; disabled: boolean; pending: string | null;
  error: { session: string; message: string } | null;
};

export function MediaCard({ row, connection, watchTime, historyPlayer }: {
  row: MediaRow; connection: ApiConnection; watchTime?: string; historyPlayer?: HistoryPlayer;
}) {
  const title = mediaTitle(row);
  const source = row.source === "youtube" ? "YouTube" :
    row.source === "anime_browser" ? row.episode_site || "Anime website" : row.source;
  const position = row.position_ms;
  const localSession = row.file_path && (row.source === "vlc" || row.source === "mediamark") ? row.id : undefined;
  return <li className="media-card">
    <div className="card-visual"><MediaArtwork seed={row.playable_id} />
      {row.source === "youtube" && row.youtube_video_id &&
        <MediaThumbnail key={row.youtube_video_id} connection={connection} identity={row.youtube_video_id} kind="youtube" />}
      {row.episode_cover_id &&
        <MediaThumbnail key={row.episode_cover_id} connection={connection} identity={row.episode_cover_id} kind="episode" />}
      <span className="source-badge">{source ?? (row.file_path ? "Local file" : "Saved item")}</span><span className={`state-badge${row.state === "playing" ? " live" : ""}`}>{row.state ?? (row.completed ? "Completed" : "Saved")}</span><span className="card-film-icon"><Icon name="film" /></span></div>
    <div className="card-body">
      {row.duration_ms != null && row.duration_ms > 0 && position !== null ? <progress className="playback-progress" aria-label={`Playback position for ${title}`} value={Math.min(position, row.duration_ms)} max={row.duration_ms} /> : <div className="position-rule" />}
      <h3 title={title}>{title}</h3>
      {watchTime && <p className="history-watch-time"><time dateTime={row.started_at ?? undefined}>{watchTime}</time></p>}
      <p className="identity-label">{row.source === "youtube"
        ? "YouTube" : `${row.identity_status === "provisional" ? "Unmatched" : "Confirmed"}${source ? ` · ${source}` : ""}`}{row.state ? ` · ${row.state}` : ""}</p>
      <div className="card-position"><span><Icon name="clock" /><span>{formatPosition(position)}</span></span><small>{row.history_key ? "latest bookmark" : "saved position"}</small></div>
      {row.active_time_ms !== undefined && <p className="active-time">{row.history_key ? "Latest session playing time:" : "Observed playing time:"} {formatPosition(row.active_time_ms)}</p>}
      {row.completed && <p className="completion-label"><Icon name="check" /> Completion recorded{row.current_session_completed === false ? " · New session in progress" : ""}</p>}
      <FileDetails row={row} />
      {historyPlayer && localSession && <div className="resume-action">
        <button type="button" className="resume-button" disabled={historyPlayer.disabled}
          aria-label={`Play ${title} in MediaMark`} onClick={() => historyPlayer.play(localSession)}>
          <Icon name="play" />{historyPlayer.pending === localSession ? "Opening…" : "Play in MediaMark"}
        </button>
        {historyPlayer.error?.session === localSession && <p role="alert">{historyPlayer.error.message}</p>}
      </div>}
      <ResumeButton connection={connection} row={row} localPlayerActive={historyPlayer?.disabled} />
    </div>
  </li>;
}
