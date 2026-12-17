type Grant = {
  port: number;
  extension_id: string;
  token: string;
  device_id: string;
  connector_instance_id: string;
};
type Checkpoint = { key: string; host: string; label: string; position: number; duration: number; pagePath?: string };
type Playback = { id: string; started: number; observed: number; sequence: number };
const chrome = (globalThis as typeof globalThis & { chrome: {
  runtime: {
    id: string;
    sendNativeMessage(host: string, message: object): Promise<{
      ready: boolean;
      grant?: { episode_writer?: Grant };
    }>;
  };
} }).chrome;

const playbacks = new Map<string, Playback>();
let cached: { grant: Grant | null; expires: number } | undefined;
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

async function discover() {
  if (cached && Date.now() < cached.expires) return cached.grant;
  const result = await chrome.runtime.sendNativeMessage("io.mediamark.youtube", { kind: "youtube_grant" })
    .catch(() => null);
  const grant = result?.ready ? result.grant?.episode_writer : undefined;
  const valid = grant && grant.extension_id === chrome.runtime.id &&
    Number.isInteger(grant.port) && grant.port > 0 && grant.port <= 65535 &&
    /^[0-9a-f]{64}$/.test(grant.token) && uuid.test(grant.device_id) && uuid.test(grant.connector_instance_id);
  cached = { grant: valid ? grant : null, expires: Date.now() + 8000 };
  return cached.grant;
}

function newPlayback(now: number): Playback {
  return { id: crypto.randomUUID(), started: now, observed: now, sequence: 0 };
}

async function post(grant: Grant, body: string, checkpoint: Checkpoint) {
  const response = await fetch(`http://127.0.0.1:${grant.port}/api/v1/episode-observations`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${grant.token}`,
      "Content-Type": "application/json",
      "X-MediaMark-Episode-Title": encodeURIComponent(checkpoint.label),
      ...(checkpoint.pagePath ? { "X-MediaMark-Episode-Page": checkpoint.pagePath } : {}),
    },
    body,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(1500),
  });
  await response.body?.cancel();
  return response.status;
}

export async function writeEpisodeCover(key: string, image: Blob) {
  const grant = await discover();
  if (!grant) return false;
  const response = await fetch(`http://127.0.0.1:${grant.port}/api/v1/episode-covers`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${grant.token}`,
      "Content-Type": "image/jpeg",
      "X-MediaMark-Episode-Key": key,
    },
    body: image,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(2500),
  });
  await response.body?.cancel();
  return response.status === 204;
}

export async function writeEpisode(checkpoint: Checkpoint) {
  let grant = await discover();
  if (!grant) return false;
  const now = performance.now();
  const key = grant.connector_instance_id + ":" + checkpoint.key;
  const previous = playbacks.get(key);
  let playback = previous && now - previous.observed < 20_000 ? previous : newPlayback(now);
  playbacks.delete(key);
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const body = JSON.stringify({
      schema_version: 1,
      event_id: crypto.randomUUID(),
      session_id: playback.id,
      device_id: grant.device_id,
      connector_instance_id: grant.connector_instance_id,
      source: "anime_browser",
      source_item_key: checkpoint.host + ":" + checkpoint.key,
      sequence: playback.sequence,
      event_type: playback.sequence === 0 ? "snapshot" : "seek",
      occurred_at: new Date().toISOString(),
      observed_monotonic_ms: Math.round(now - playback.started),
      position_ms: checkpoint.position,
      duration_ms: checkpoint.duration,
      playback_rate: 1,
      observed_state: "paused",
      reason: playback.sequence === 0 ? "startup" : "observed",
    });
    let status = await post(grant, body, checkpoint).catch(() => 0);
    if (status === 0) status = await post(grant, body, checkpoint).catch(() => 0);
    if (status === 0 || status === 401 || status === 403) {
      cached = undefined;
      const replacement = await discover();
      if (replacement && replacement.device_id === grant.device_id &&
          replacement.connector_instance_id === grant.connector_instance_id &&
          (replacement.port !== grant.port || replacement.token !== grant.token)) {
        grant = replacement;
        status = await post(grant, body, checkpoint).catch(() => 0);
      }
    }
    if (status === 200 || status === 201) {
      if (playbacks.size >= 64) {
        const oldest = playbacks.keys().next().value;
        if (oldest !== undefined) playbacks.delete(oldest);
      }
      playbacks.set(key, { ...playback, observed: now, sequence: playback.sequence + 1 });
      return true;
    }
    if (status !== 409) return false;
    // The desktop may have closed this epoch when recovering after a restart.
    playback = newPlayback(now);
  }
  return false;
}
