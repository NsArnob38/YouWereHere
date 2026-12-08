import { convertFileSrc, invoke } from "@tauri-apps/api/core";
import { apiGet, LocalApiError, type ApiConnection } from "./api";
import { suggestFilename, sortImports, type ImportEntry } from "./filenameParser";
export type { ImportEntry } from "./filenameParser";

export type LocalItem = { id: string; playable_id: string; title: string; kind: string; position_ms: number; last_session_id: string | null; season_number: number | null; episode_number: number | null; series_title?: string | null; absolute_number?: number | null };
export type LocalPage = { items: LocalItem[]; next_cursor: string | null };
export type LibraryGroup = { id: string; title: string; kind: string; playable_count: number };
export type GroupPage = { items: LibraryGroup[]; next_cursor: string | null };
export type EpisodePage = LocalPage & { seasons: number[] };
export type Neighbors = { previous: LocalItem | null; next: LocalItem | null };

export async function libraryGroups(connection: ApiConnection, search: string, kind: string, cursor: string | null, signal: AbortSignal): Promise<GroupPage> {
  const query = new URLSearchParams({ search, limit: "40" });
  if (kind) query.set("kind", kind); if (cursor) query.set("cursor", cursor);
  const value = await apiGet(connection, `/api/v1/local-library?${query}`, signal);
  if (!value || typeof value !== "object" || !("items" in value) || !Array.isArray(value.items) ||
    !value.items.every(row => row && typeof row.id === "string" && typeof row.title === "string" && typeof row.kind === "string" && Number.isSafeInteger(row.playable_count) && row.playable_count >= 1) ||
    !("next_cursor" in value) || !(value.next_cursor === null || typeof value.next_cursor === "string")) throw new Error("Invalid library response");
  return value as GroupPage;
}

export async function groupEpisodes(connection: ApiConnection, group: string, season: string, cursor: string | null, signal: AbortSignal): Promise<EpisodePage> {
  const query = new URLSearchParams({ limit: "100" }); if (season !== "") query.set("season", season); if (cursor) query.set("cursor", cursor);
  const value = await apiGet(connection, `/api/v1/local-library/${encodeURIComponent(group)}?${query}`, signal);
  if (!value || typeof value !== "object" || !("items" in value) || !Array.isArray(value.items) || !("seasons" in value) || !Array.isArray(value.seasons) ||
      !value.seasons.every(Number.isSafeInteger) || !("next_cursor" in value) || !(value.next_cursor === null || typeof value.next_cursor === "string") ||
      !value.items.every(row => row && typeof row.id === "string" && typeof row.title === "string" && Number.isSafeInteger(row.position_ms))) throw new Error("Invalid episode response");
  return value as EpisodePage;
}

export async function episodeNeighbors(connection: ApiConnection, asset: string, signal: AbortSignal): Promise<Neighbors> {
  const value = await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/neighbors`, signal);
  if (!value || typeof value !== "object" || !("previous" in value) || !("next" in value) ||
      ![value.previous, value.next].every(row => row === null || typeof row === "object" && "id" in row && typeof row.id === "string" && "title" in row && typeof row.title === "string")) throw new Error("Invalid episode navigation");
  return value as Neighbors;
}
export type PlayerSession = { session_id: string; position_ms: number; title: string };
export type PlayerSample = { event_id: string; sequence: number; elapsed_ms: number;
  kind: "heartbeat" | "play" | "pause" | "seek" | "stop"; state: "playing" | "paused" | "stopped";
  position_ms: number; duration_ms: number | null; rate: number };

export async function chooseMedia(): Promise<ImportEntry[]> {
  const files = await invoke<string[]>("select_media_files");
  if (!Array.isArray(files) || files.length > 50 || !files.every(path => typeof path === "string")) throw new Error("File picker unavailable");
  return sortImports(files.map(suggestFilename));
}

export async function chooseFolder(): Promise<{ entries: ImportEntry[]; skipped: number; truncated: boolean }> {
  const value = await invoke<{ files: string[]; skipped: number; truncated: boolean }>("select_media_folder");
  if (!value || !Array.isArray(value.files) || value.files.length > 1000 || !value.files.every(path => typeof path === "string") ||
      !Number.isSafeInteger(value.skipped) || value.skipped < 0 || typeof value.truncated !== "boolean") throw new Error("Folder picker unavailable");
  return { entries: sortImports(value.files.map(suggestFilename)), skipped: value.skipped, truncated: value.truncated };
}

type ImportBatch = { kind: "movie" | "episode"; series_id?: string; series_title?: string; season?: number; files: { path: string; title: string; episode_number?: number }[] };
export function planImports(entries: ImportEntry[]): ImportBatch[] {
  const groups = new Map<string, ImportBatch>();
  const batches: ImportBatch[] = [];
  for (const entry of entries) {
    const parent = entry.kind === "episode" ? { ...(entry.series_id ? { series_id: entry.series_id } : { series_title: entry.series_title.trim() }), season: entry.season } : {};
    if (entry.kind === "episode" && ((!entry.series_id && !entry.series_title.trim()) || !Number.isInteger(entry.season) || entry.season < 0 || entry.season > 9999 || !Number.isInteger(entry.episode_number) || entry.episode_number < 1 || entry.episode_number > 999999)) throw new Error("Review episode details");
    const key = JSON.stringify([entry.kind, parent]);
    const file = { path: entry.path, title: entry.title, ...(entry.kind === "episode" ? { episode_number: entry.episode_number } : {}) };
    let batch = groups.get(key);
    if (!batch || batch.files.length >= 50 || new TextEncoder().encode(JSON.stringify({ ...batch, files: [...batch.files, file] })).length > 16 * 1024) {
      batch = { kind: entry.kind, ...parent, files: [] }; groups.set(key, batch); batches.push(batch);
    }
    batch.files.push(file);
    if (new TextEncoder().encode(JSON.stringify(batch)).length > 16 * 1024) throw new LocalApiError("import_batch_too_large");
  }
  return batches;
}

export async function listLocal(connection: ApiConnection, cursor: string | null, signal: AbortSignal): Promise<LocalPage> {
  const value = await apiGet(connection, `/api/v1/local-media?limit=50${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, signal);
  if (typeof value !== "object" || value === null || !("items" in value) || !Array.isArray(value.items) ||
      !("next_cursor" in value) || !(value.next_cursor === null || typeof value.next_cursor === "string") ||
      !value.items.every(row => typeof row === "object" && row !== null && typeof row.id === "string" && typeof row.title === "string" && typeof row.kind === "string" &&
        Number.isSafeInteger(row.position_ms) && row.position_ms >= 0 && (row.last_session_id === null || typeof row.last_session_id === "string"))) throw new Error("Invalid local media response");
  return value as LocalPage;
}

export async function importLocal(connection: ApiConnection, body: object): Promise<void> {
  if (new TextEncoder().encode(JSON.stringify(body)).length > 16 * 1024) throw new LocalApiError("import_batch_too_large");
  await apiGet(connection, "/api/v1/local-media/import", AbortSignal.timeout(15000), "POST", body);
}

export async function localFromHistory(connection: ApiConnection, session: string, signal: AbortSignal): Promise<LocalItem> {
  const item = await apiGet(connection, `/api/v1/local-playback/from-history/${encodeURIComponent(session)}`, signal, "POST");
  if (!item || typeof item !== "object" || !("id" in item) || typeof item.id !== "string" ||
      !("title" in item) || typeof item.title !== "string" || !("kind" in item) || typeof item.kind !== "string" ||
      !("position_ms" in item) || typeof item.position_ms !== "number" ||
      !Number.isSafeInteger(item.position_ms) || item.position_ms < 0) throw new Error("Invalid history playback item");
  return item as LocalItem;
}

export async function mediaUrl(asset: string): Promise<string> {
  return convertFileSrc(await invoke<string>("prepare_media_file", { asset }));
}

export async function prepareLocal(connection: ApiConnection, asset: string, signal: AbortSignal, preparing: () => void): Promise<boolean> {
  let result = await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/prepare`, AbortSignal.any([signal, AbortSignal.timeout(10000)]), "POST");
  const deadline = Date.now() + 610000;
  while (typeof result === "object" && result !== null && "state" in result && result.state === "preparing") {
    preparing();
    if (Date.now() >= deadline) throw new Error("Audio preparation timed out");
    await new Promise<void>((resolve, reject) => {
      if (signal.aborted) { reject(new Error("Cancelled")); return; }
      const abort = () => { clearTimeout(timer); reject(new Error("Cancelled")); };
      const timer = setTimeout(() => { signal.removeEventListener("abort", abort); resolve(); }, 500);
      signal.addEventListener("abort", abort, { once: true });
    });
    result = await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/preparation`, AbortSignal.any([signal, AbortSignal.timeout(7000)]));
  }
  if (typeof result !== "object" || result === null || !("state" in result) || result.state !== "ready" || !("converted" in result) || typeof result.converted !== "boolean") throw new Error("Audio preparation failed");
  return result.converted;
}

export async function startLocal(connection: ApiConnection, asset: string): Promise<PlayerSession> {
  const value = await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/play`, AbortSignal.timeout(7000), "POST");
  if (typeof value !== "object" || value === null || !("session_id" in value) || typeof value.session_id !== "string" ||
      !("title" in value) || typeof value.title !== "string" || !("position_ms" in value) || typeof value.position_ms !== "number" ||
      !Number.isSafeInteger(value.position_ms) || value.position_ms < 0) throw new Error("Invalid playback session");
  return value as PlayerSession;
}

export async function observeLocal(connection: ApiConnection, session: string, sample: PlayerSample): Promise<void> {
  await apiGet(connection, `/api/v1/local-playback/${encodeURIComponent(session)}/observations`, AbortSignal.timeout(7000), "POST", sample);
}
export async function closeLocal(connection: ApiConnection, session: string): Promise<void> {
  await apiGet(connection, `/api/v1/local-playback/${encodeURIComponent(session)}/close`, AbortSignal.timeout(7000), "POST");
}
export async function localInVlc(connection: ApiConnection, asset: string): Promise<void> {
  await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/vlc`, AbortSignal.timeout(25000), "POST");
}

// One immutable pending sample at a time. Retries reuse IDs/body; no unbounded queue.
export class PlayerPublisher {
  private queue: PlayerSample[] = [];
  private running: Promise<void> | null = null;
  private sequence = 0;
  private epoch: number | null = null;
  constructor(private connection: ApiConnection, public session: string, private failed: () => void,
    private clock = () => performance.now(), private newId = () => crypto.randomUUID()) {}
  capture(video: Pick<HTMLVideoElement, "currentTime" | "duration" | "paused" | "playbackRate">, kind: PlayerSample["kind"], stopped = false) {
    if (!Number.isFinite(video.currentTime) || !Number.isFinite(video.playbackRate) || video.playbackRate <= 0 || video.playbackRate > 16) return;
    if (this.queue.length >= 32 || this.sequence >= 89000) { this.failed(); return; }
    this.epoch ??= this.clock();
    this.queue.push({ event_id: this.newId(), sequence: this.sequence++, elapsed_ms: Math.max(0, Math.floor(this.clock() - this.epoch)), kind,
      state: stopped ? "stopped" : video.paused ? "paused" : "playing", position_ms: Math.max(0, Math.floor(video.currentTime * 1000)),
      duration_ms: Number.isFinite(video.duration) && video.duration > 0 ? Math.max(1, Math.floor(video.duration * 1000)) : null, rate: video.playbackRate });
    void this.flush().catch(() => this.failed());
  }
  async flush(): Promise<void> {
    if (this.running) return this.running;
    this.running = (async () => {
      while (this.queue.length) {
        const sample = this.queue[0];
        await observeLocal(this.connection, this.session, sample);
        this.queue.shift();
      }
    })();
    try { await this.running; } finally { this.running = null; }
  }
  async close() { await this.flush(); await closeLocal(this.connection, this.session); }
}
