import { prepareForVlc } from "./playbackHandoff";

export type ApiConnection = { base_url: string; token: string };

export type VlcStatus = {
  enabled: boolean; state: "disabled" | "connecting" | "connected" | "degraded" | "failed";
  error_code: string | null; port: number; last_observed_at: string | null; last_playback_state: string | null;
  automatic_enabled?: boolean; credential_saved?: boolean; setup_error?: string | null;
};

export async function getVlcStatus(connection: ApiConnection, signal: AbortSignal): Promise<VlcStatus> {
  const body = await apiGet(connection, "/api/v1/connectors", signal);
  if (typeof body !== "object" || body === null || !("vlc" in body) || typeof body.vlc !== "object" || body.vlc === null) throw new Error("Invalid connection response");
  const status = body.vlc;
  if (!("enabled" in status) || typeof status.enabled !== "boolean" || !("state" in status) ||
      !["disabled", "connecting", "connected", "degraded", "failed"].includes(String(status.state)) ||
      !("error_code" in status) || !(status.error_code === null || typeof status.error_code === "string") ||
      !("port" in status) || typeof status.port !== "number" || !Number.isInteger(status.port) || status.port < 1 || status.port > 65535 ||
      !("last_observed_at" in status) || !(status.last_observed_at === null || typeof status.last_observed_at === "string") ||
      !("last_playback_state" in status) || !(status.last_playback_state === null || ["playing", "paused", "stopped"].includes(String(status.last_playback_state)))) throw new Error("Invalid connection response");
  if (("automatic_enabled" in status && typeof status.automatic_enabled !== "boolean") ||
      ("credential_saved" in status && typeof status.credential_saved !== "boolean") ||
      ("setup_error" in status && status.setup_error !== null && typeof status.setup_error !== "string")) throw new Error("Invalid connection response");
  return status as VlcStatus;
}

export async function enableVlc(connection: ApiConnection, port: number, password: string): Promise<void> {
  await apiGet(connection, "/api/v1/connectors/vlc/enable", AbortSignal.timeout(5000), "POST", { port, password });
}

export async function disableVlc(connection: ApiConnection): Promise<void> {
  await apiGet(connection, "/api/v1/connectors/vlc/disable", AbortSignal.timeout(7000), "POST");
}

export async function resumeSession(connection: ApiConnection, session: string): Promise<number> {
  await prepareForVlc();
  const value = await apiGet(connection, `/api/v1/sessions/${encodeURIComponent(session)}/resume`, AbortSignal.timeout(25000), "POST");
  if (typeof value !== "object" || value === null || !("status" in value) || value.status !== "resumed" ||
      !("verified_position_ms" in value) || typeof value.verified_position_ms !== "number" ||
      !Number.isSafeInteger(value.verified_position_ms) || value.verified_position_ms < 0) throw new Error("Invalid resume response");
  return value.verified_position_ms;
}

export async function setupAutomaticVlc(connection: ApiConnection, port: number, password: string): Promise<void> {
  await apiGet(connection, "/api/v1/connectors/vlc/automatic/setup", AbortSignal.timeout(7000), "POST", { port, password });
}

export async function startAutomaticVlc(connection: ApiConnection): Promise<void> {
  await apiGet(connection, "/api/v1/connectors/vlc/automatic/start", AbortSignal.timeout(7000), "POST");
}

export async function forgetAutomaticVlc(connection: ApiConnection): Promise<void> {
  await apiGet(connection, "/api/v1/connectors/vlc/automatic/forget", AbortSignal.timeout(7000), "POST");
}

export class LocalApiError extends Error {
  constructor(public readonly code: string) { super("Local API request failed"); }
}

async function localRequest(connection: ApiConnection, path: string, signal: AbortSignal,
  method: "GET" | "POST" | "PUT" = "GET", body?: object): Promise<Response> {
  const url = new URL(connection.base_url);
  if (
    url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !url.port ||
    url.username || url.password || url.pathname !== "/" || url.search || url.hash ||
    !/^[0-9a-f]{64}$/.test(connection.token)
  ) throw new Error("Invalid local API connection");
  return fetch(`${url.origin}${path}`, {
    method,
    headers: body ? { Authorization: `Bearer ${connection.token}`, "Content-Type": "application/json" }
      : { Authorization: `Bearer ${connection.token}` },
    body: body ? JSON.stringify(body) : undefined,
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal,
  });
}

export async function apiGet(connection: ApiConnection, path: string, signal: AbortSignal,
  method: "GET" | "POST" | "PUT" = "GET", body?: object): Promise<unknown> {
  const response = await localRequest(connection, path, signal, method, body);
  if (!response.ok) {
    const value: unknown = await response.json().catch(() => null);
    if (typeof value === "object" && value !== null && "error" in value &&
        typeof value.error === "object" && value.error !== null && "code" in value.error &&
        typeof value.error.code === "string") throw new LocalApiError(value.error.code);
    throw new Error("Local API is unavailable");
  }
  return response.json();
}

export async function getYouTubeThumbnail(connection: ApiConnection, videoId: string, signal: AbortSignal): Promise<Blob | null> {
  if (videoId.length !== 11 || !/^[A-Za-z0-9_-]+$/.test(videoId)) return null;
  return getCardImage(connection, `/api/v1/youtube/thumbnails/${videoId}`, 128 * 1024, signal);
}

export async function getEpisodeCover(connection: ApiConnection, coverId: string, signal: AbortSignal): Promise<Blob | null> {
  if (!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(coverId)) return null;
  return getCardImage(connection, `/api/v1/episode-covers/${coverId}`, 16 * 1024, signal);
}

async function getCardImage(connection: ApiConnection, path: string, limit: number, signal: AbortSignal) {
  const response = await localRequest(connection, path, signal);
  if (!response.ok || response.headers.get("Content-Type") !== "image/jpeg") return null;
  const image = await response.blob();
  return image.size > 0 && image.size <= limit ? image : null;
}

export type CatalogKind = "media-items" | "playable-items" | "source-assets";
export type CatalogRow = {
  id: string; kind?: string; canonical_title?: string; display_title?: string; title?: string;
  identity_status?: string; parent_media_id?: string | null; media_id?: string | null;
  season_number?: number | null; episode_number?: number | null; absolute_number?: number | null;
  release_year?: number | null; duration_ms?: number | null; source?: string; revision?: number;
};
export type CatalogPage = { items: CatalogRow[]; next_cursor: string | null };

export async function getCatalog(connection: ApiConnection, kind: CatalogKind, q: string,
  cursor: string | null, signal: AbortSignal): Promise<CatalogPage> {
  const parameters = new URLSearchParams({ q, limit: "200" });
  if (cursor) parameters.set("cursor", cursor);
  const value = await apiGet(connection, `/api/v1/catalog/${kind}?${parameters}`, signal);
  if (typeof value !== "object" || value === null || !("items" in value) || !Array.isArray(value.items) ||
    !("next_cursor" in value) || !(value.next_cursor === null || typeof value.next_cursor === "string") ||
    !value.items.every((row: unknown) => typeof row === "object" && row !== null && "id" in row && typeof row.id === "string" &&
      (kind === "media-items" ? "canonical_title" in row && typeof row.canonical_title === "string" :
        kind === "playable-items" ? "display_title" in row && typeof row.display_title === "string" :
          "title" in row && typeof row.title === "string" && "revision" in row && Number.isSafeInteger(row.revision)))) {
    throw new Error("Invalid catalog response");
  }
  return value as CatalogPage;
}

export async function saveCatalog(connection: ApiConnection, kind: "media-items" | "playable-items", body: object, identity?: string): Promise<void> {
  await apiGet(connection, `/api/v1/${kind}${identity ? `/${encodeURIComponent(identity)}` : ""}`,
    AbortSignal.timeout(5000), identity ? "PUT" : "POST", body);
}

export async function confirmMatch(connection: ApiConnection, source: CatalogRow, playable: string): Promise<void> {
  await apiGet(connection, `/api/v1/source-assets/${encodeURIComponent(source.id)}/match`, AbortSignal.timeout(5000), "PUT",
    { playable_id: playable, expected_revision: source.revision });
}

export async function checkApiReadiness(connection: ApiConnection, signal: AbortSignal): Promise<void> {
  const body = await apiGet(connection, "/api/v1/ready", signal);
  if (
    typeof body !== "object" || body === null || !("status" in body) || body.status !== "ready" ||
    !("components" in body) || typeof body.components !== "object" || body.components === null ||
    !("api" in body.components) || body.components.api !== "ready" ||
    !("storage" in body.components) || body.components.storage !== "ready"
  ) throw new Error("Local API is not ready");
}

export type MediaRow = {
  id?: string; playable_id: string; device_id: string; title: string;
  identity_status: "provisional" | "confirmed"; position_ms: number | null;
  completed: boolean; state?: string; active_time_ms?: number;
  current_session_completed?: boolean; source?: string;
  file_path?: string | null;
  youtube_video_id?: string;
  youtube_channel?: string;
  youtube_category?: string;
  youtube_description?: string;
  episode_site?: string;
  episode_path?: string;
  episode_cover_id?: string;
  duration_ms?: number | null;
  last_session_id?: string;
  started_at?: string | null;
  first_ingest_ordinal?: number | null;
  playable_kind?: string;
  series_id?: string | null;
  series_title?: string | null;
  season_number?: number | null;
  episode_number?: number | null;
  history_key?: string;
};
export type MediaPage = { items: MediaRow[]; next_cursor: string | null };
export type HistorySource = "all" | "youtube" | "local" | "anime";

export type YouTubeCategoryVideo = {
  youtube_video_id: string;
  title: string;
  youtube_channel: string | null;
  youtube_category: string | null;
  youtube_description: string | null;
  started_at: string | null;
  first_ingest_ordinal: number;
};

const categoryVideoId = /^[A-Za-z0-9_-]{11}$/;

export async function getYouTubeCategoryPage(connection: ApiConnection, cursor: string | null, signal: AbortSignal) {
  const query = cursor === null ? "" : `?cursor=${encodeURIComponent(cursor)}`;
  const body = await apiGet(connection, "/api/v1/youtube/category-history" + query, signal);
  const nullableText = (value: unknown) => value === null || typeof value === "string";
  if (!body || typeof body !== "object" || !("items" in body) || !Array.isArray(body.items) ||
      !("next_cursor" in body) || !(body.next_cursor === null ||
        (typeof body.next_cursor === "string" && categoryVideoId.test(body.next_cursor))) ||
      !body.items.every((item: unknown) => {
        if (!item || typeof item !== "object") return false;
        const row = item as Record<string, unknown>;
        return typeof row.youtube_video_id === "string" && categoryVideoId.test(row.youtube_video_id) &&
          typeof row.title === "string" && nullableText(row.started_at) && nullableText(row.youtube_channel) &&
          nullableText(row.youtube_category) && nullableText(row.youtube_description) &&
          Number.isSafeInteger(row.first_ingest_ordinal);
      })) throw new Error("Invalid YouTube category history");
  return body as { items: YouTubeCategoryVideo[]; next_cursor: string | null };
}

export async function getMediaPage(connection: ApiConnection, kind: "sessions" | "progress",
  cursor: string | null, signal: AbortSignal, history?: HistorySource): Promise<MediaPage> {
  const query = new URLSearchParams({ limit: "50" });
  if (cursor) query.set("cursor", cursor);
  if (history) query.set("history", history);
  const body = await apiGet(connection, `/api/v1/${kind}?${query}`, signal);
  if (typeof body !== "object" || body === null || !("items" in body) || !Array.isArray(body.items) ||
      !("next_cursor" in body) || !(body.next_cursor === null || typeof body.next_cursor === "string") ||
      !body.items.every((row: unknown) => typeof row === "object" && row !== null &&
        "playable_id" in row && typeof row.playable_id === "string" &&
        "device_id" in row && typeof row.device_id === "string" &&
        "title" in row && typeof row.title === "string" &&
        (!("file_path" in row) || row.file_path === null || typeof row.file_path === "string") &&
        (!("youtube_video_id" in row) || ("source" in row && row.source === "youtube" &&
          typeof row.youtube_video_id === "string" && /^[A-Za-z0-9_-]{11}$/.test(row.youtube_video_id))) &&
        [("youtube_channel" in row ? row.youtube_channel : undefined),
          ("youtube_category" in row ? row.youtube_category : undefined),
          ("youtube_description" in row ? row.youtube_description : undefined)]
          .every(label => label === undefined || ("source" in row && row.source === "youtube" &&
            typeof label === "string" && label.length <= 512)) &&
        (!("duration_ms" in row) || row.duration_ms === null || (typeof row.duration_ms === "number" && Number.isSafeInteger(row.duration_ms) && row.duration_ms >= 0)) &&
        (!("last_session_id" in row) || typeof row.last_session_id === "string") &&
        (!("started_at" in row) || row.started_at === null || typeof row.started_at === "string") &&
        (!("series_title" in row) || row.series_title === null || typeof row.series_title === "string") &&
        (!("history_key" in row) || typeof row.history_key === "string") &&
        "identity_status" in row && ["provisional", "confirmed"].includes(String(row.identity_status)) &&
        "position_ms" in row && (row.position_ms === null || (typeof row.position_ms === "number" && Number.isSafeInteger(row.position_ms) && row.position_ms >= 0)) &&
        "completed" in row && typeof row.completed === "boolean" &&
        (kind !== "sessions" || ("id" in row && typeof row.id === "string" && "state" in row && typeof row.state === "string" &&
          "active_time_ms" in row && typeof row.active_time_ms === "number" && Number.isSafeInteger(row.active_time_ms) && row.active_time_ms >= 0)))) {
    throw new Error("Invalid media response");
  }
  return body as MediaPage;
}
