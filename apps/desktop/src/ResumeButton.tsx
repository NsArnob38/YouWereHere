import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { LocalApiError, resumeSession, type ApiConnection, type MediaRow } from "./api";
import { Icon } from "./Icon";

const messages: Record<string, string> = {
  resume_file_missing: "This file was moved or deleted. Play its new location in VLC to track it again.",
  resume_file_unavailable: "The file could not be read. Check its drive and permissions.",
  resume_path_unavailable: "A valid local file path is not available for this item.",
  resume_position_unavailable: "No saved position is available for this session.",
  resume_position_out_of_range: "The saved position is outside the current file's duration. Check VLC before playing.",
  vlc_connection_required: "Enable VLC tracking in Connections before resuming.",
  resume_source_unavailable: "This saved session is not available through the current local connection.",
  vlc_unavailable: "VLC is unavailable. Open VLC with its configured local interface and try again.",
  vlc_launch_unavailable: "VLC could not be launched. Open it normally, then try Resume again.",
  authentication_failed: "VLC rejected the saved password. Check Connections.",
  wrong_endpoint_owner: "Another application owns the selected VLC port. Check Connections.",
  loopback_required: "VLC must listen only on 127.0.0.1. Check Connections.",
  ambiguous_endpoint: "The VLC endpoint is ambiguous. Check Connections.",
  unsupported_version: "This resume adapter supports VLC 3.0.23 / API 3.",
  resume_busy: "Another player action is in progress. Try again shortly.",
  resume_cancelled: "Resume was cancelled because tracking stopped. Check VLC's current state.",
  player_changed: "VLC restarted during the action. Check the player before trying again.",
  storage_unavailable: "Saved observations are still being committed. Try again shortly.",
};

export function ResumeButton({ connection, row, localPlayerActive = false }: {
  connection: ApiConnection; row: MediaRow; localPlayerActive?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ position: number; message: string; failed?: boolean } | null>(null);
  const session = row.id ?? row.last_session_id;
  const videoId = row.source === "youtube" ? row.youtube_video_id : undefined;
  const positionMs = row.position_ms;
  if (row.episode_site && positionMs !== null && positionMs > 0) {
    if (!row.episode_path) return <p>Open this episode on its site again to save a resume link.</p>;
    async function openEpisode(brave: boolean) {
      if (positionMs === null) return;
      setBusy(true);
      setResult(null);
      try {
        await invoke("open_episode_bookmark", {
          host: row.episode_site, path: row.episode_path, positionMs, brave,
        });
        setResult({ position: positionMs, message: "Page opened. Press Play if prompted to resume with the extension." });
      } catch (error) {
        const message = error === "brave_unavailable"
          ? "Could not start Brave. Try the default browser."
          : error === "youtube_browser_unavailable"
            ? "Could not start the default browser. Try Brave."
            : error === "invalid_episode_bookmark"
              ? "This saved link is invalid. Revisit the episode to refresh it."
              : "MediaMark could not launch episode links. Check for a desktop update.";
        setResult({ position: positionMs, failed: true, message });
      } finally {
        setBusy(false);
      }
    }
    return <div className="resume-action episode-resume">
      <button className="resume-button" type="button" disabled={busy} onClick={() => void openEpisode(true)}>
        <Icon name="play" />Resume in Brave
      </button>
      <button className="resume-button" type="button" disabled={busy} onClick={() => void openEpisode(false)}>
        Default browser
      </button>
      {result?.position === positionMs && <p role={result.failed ? "alert" : "status"}>{result.message}</p>}
    </div>;
  }
  if (positionMs === null || (!videoId && (!session || !row.file_path))) return null;
  const currentResult = result?.position === positionMs ? result : null;
  const destination = videoId ? "on YouTube" : "in VLC";
  return <div className="resume-action"><button className="resume-button" disabled={busy || (!videoId && localPlayerActive)} aria-label={`Resume ${row.title} ${destination}`} onClick={async () => {
    setBusy(true);
    setResult(null);
    try {
      if (videoId) {
        await invoke("open_youtube_bookmark", { videoId, positionMs });
        setResult({ position: positionMs, message: "Opened YouTube at the saved timestamp." });
        return;
      }
      if (!session) return;
      const position = await resumeSession(connection, session);
      const seconds = Math.floor(position / 1000);
      setResult({ position: positionMs,
        message: `VLC resumed. Verified position: ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}.` });
    } catch (error) {
      setResult({ position: positionMs, failed: true, message: videoId ? "Could not open YouTube in your default browser."
        : error instanceof LocalApiError && messages[error.code] ? messages[error.code]
        : "Resume could not be verified. VLC may have opened or paused the file; check the player before retrying." });
    } finally { setBusy(false); }
  }}><Icon name="play" />{busy ? "Opening…" : `Resume ${destination}`}</button>{currentResult && <p role={currentResult.failed ? "alert" : "status"}>{currentResult.message}</p>}</div>;
}
