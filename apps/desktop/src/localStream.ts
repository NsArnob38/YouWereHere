import type Hls from "hls.js";
import { apiGet, type ApiConnection } from "./api";

// One explicit local playback lifetime. Nothing is sent to a remote host.
export class LocalStream {
  private player: Hls | null = null;
  private closing: Promise<void> | null = null;
  constructor(private connection: ApiConnection, private path: string, private Engine: typeof Hls) {}
  attach(video: HTMLVideoElement, position: number, failed: () => void) {
    const root = `${this.connection.base_url}${this.path}`;
    const player = new this.Engine({ enableWorker: false, startPosition: position,
      maxBufferLength: 12, maxMaxBufferLength: 18, backBufferLength: 18,
      maxBufferSize: 32 * 1024 * 1024, manifestLoadingTimeOut: 8000, fragLoadingTimeOut: 30000,
      xhrSetup: (xhr, url) => {
        if (url !== `${root}/index.m3u8` && !new RegExp(`^${root.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}/segment/[0-9]+\\.ts$`).test(url)) throw new Error("Invalid local stream destination");
        if (xhr.readyState === 0) xhr.open("GET", url, true);
        xhr.setRequestHeader("Authorization", `Bearer ${this.connection.token}`);
      },
    });
    this.player = player;
    player.on(this.Engine.Events.ERROR, (_event, data) => { if (data.fatal && this.player === player) failed(); });
    player.loadSource(`${root}/index.m3u8`); player.attachMedia(video);
  }
  close(): Promise<void> {
    this.player?.destroy(); this.player = null;
    this.closing ??= apiGet(this.connection, `${this.path}/close`, AbortSignal.timeout(10000), "POST").then(() => {});
    // Failed cleanup remains retryable; do not turn a rejected promise into success.
    return this.closing.catch(error => { this.closing = null; throw error; });
  }
}

export async function openLocalStream(connection: ApiConnection, asset: string): Promise<LocalStream | null> {
  if (typeof MediaSource === "undefined") return null;
  const result = await apiGet(connection, `/api/v1/local-media/${encodeURIComponent(asset)}/stream`, AbortSignal.timeout(8000), "POST");
  if (!result || typeof result !== "object" || !("streaming" in result) || typeof result.streaming !== "boolean") throw new Error("Invalid stream response");
  if (!result.streaming) return null;
  if (!("stream_id" in result) || typeof result.stream_id !== "string" || !/^[0-9a-f-]{36}$/.test(result.stream_id)) throw new Error("Invalid stream identity");
  const path = `/api/v1/local-media/${encodeURIComponent(asset)}/stream/${result.stream_id}`;
  // Compatible files never load the HLS engine; it remains a local lazy chunk.
  const { default: Engine } = await import("hls.js");
  const controller = new LocalStream(connection, path, Engine);
  if (!Engine.isSupported()) { await controller.close(); return null; }
  return controller;
}
