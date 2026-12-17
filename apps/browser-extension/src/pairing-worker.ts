import { sendPlaybackEvent } from "./loopback-writer.js";
import "./site-worker.js";

type Sender = { id?: string; frameId?: number; tab?: { id?: number }; url?: string };
type PlayerLabels = { category?: string; description?: string };
const chrome = (globalThis as typeof globalThis & { chrome: {
  runtime: {
    id: string;
    getURL(path: string): string;
    onStartup: { addListener(listener: () => void): void };
    onInstalled: { addListener(listener: () => void): void };
    sendNativeMessage(host: string, message: object): Promise<{ ready: boolean; grant?: YouTubeGrant }>;
    onMessage: { addListener(listener: (value: unknown, sender: Sender,
      reply: (accepted: boolean | "reset") => void) => boolean): void };
  };
  storage: {
    session: {
      get(key: string): Promise<{ youtubeGrant?: YouTubeSessionGrant; observerTabsBound?: boolean }>;
      set(data: { observerTabsBound: boolean }): Promise<void>;
    };
    local: {
      get(key: string): Promise<{ youtubeTrackingEnabled?: boolean }>;
      set(data: { youtubeTrackingEnabled: boolean }): Promise<void>;
    };
  };
  permissions: {
    contains(value: { origins: string[] }): Promise<boolean>;
    onAdded: { addListener(listener: () => void): void };
    onRemoved: { addListener(listener: () => void): void };
  };
  tabs: {
    get(id: number): Promise<{ url?: string }>;
    query(filter: { url: string }): Promise<{ id?: number }[]>;
    onUpdated: { addListener(listener: (
      id: number, change: { status?: string }, tab: { url?: string },
    ) => void): void };
  };
  scripting: {
    executeScript(injection: { target: { tabId: number }; files: string[] }): Promise<unknown>;
    executeScript(injection: {
      target: { tabId: number }; world: "MAIN"; func: (videoId: string) => PlayerLabels | undefined; args: [string];
    }): Promise<{ result?: unknown }[]>;
    getRegisteredContentScripts(filter: { ids: string[] }): Promise<{ id: string }[]>;
    registerContentScripts(scripts: { id: string; matches: string[]; js: string[]; runAt: string }[]): Promise<void>;
    unregisterContentScripts(filter: { ids: string[] }): Promise<void>;
  };
} }).chrome;

const access = { origins: ["https://www.youtube.com/*", "http://127.0.0.1/*"] };
const registration = "mediamark-youtube-observer";
const registrationFilter = { ids: [registration] };
let settings = Promise.resolve();

function changeSettings(action: () => Promise<void>) {
  const result = settings.then(action);
  settings = result.catch(() => {});
  return result;
}

async function isRegistered() {
  return (await chrome.scripting.getRegisteredContentScripts(registrationFilter)).length > 0;
}

async function registerObserver() {
  await chrome.scripting.registerContentScripts([{
    id: registration, matches: [access.origins[0]], js: ["observer.js", "auto-start.js"], runAt: "document_idle",
  }]);
}

async function restoreObserver() {
  const { youtubeTrackingEnabled } = await chrome.storage.local.get("youtubeTrackingEnabled");
  if (!await chrome.permissions.contains(access)) return;
  const registered = await isRegistered();
  if (youtubeTrackingEnabled === undefined && registered) {
    await chrome.storage.local.set({ youtubeTrackingEnabled: true });
  } else if (youtubeTrackingEnabled !== true) {
    return;
  }
  if (!registered) await registerObserver();
  // A known registration covers new loads. Existing documents need the new extension context too.
  const { observerTabsBound } = await chrome.storage.session.get("observerTabsBound");
  if (!registered || !observerTabsBound) {
    const tabs = await chrome.tabs.query({ url: access.origins[0] });
    await Promise.allSettled(tabs.flatMap(tab => tab.id === undefined ? [] : [
      chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["observer.js", "auto-start.js"] }),
    ]));
    await chrome.storage.session.set({ observerTabsBound: true });
  }
}

async function trackingEnabled() {
  const { youtubeTrackingEnabled } = await chrome.storage.local.get("youtubeTrackingEnabled");
  return youtubeTrackingEnabled === true && await chrome.permissions.contains(access) && await isRegistered();
}

function restoreSettings() { void changeSettings(restoreObserver).catch(() => {}); }
chrome.runtime.onStartup.addListener(restoreSettings);
chrome.runtime.onInstalled.addListener(restoreSettings);
chrome.permissions.onAdded.addListener(restoreSettings);
chrome.permissions.onRemoved.addListener(restoreSettings);
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status !== "complete" || !tab.url?.startsWith("https://www.youtube.com/")) return;
  void changeSettings(async () => {
    const { youtubeTrackingEnabled } = await chrome.storage.local.get("youtubeTrackingEnabled");
    if (youtubeTrackingEnabled !== true || !await chrome.permissions.contains(access)) return;
    if (!await isRegistered()) await registerObserver();
    if (!(await chrome.tabs.get(tabId)).url?.startsWith("https://www.youtube.com/")) return;
    await chrome.scripting.executeScript({
      target: { tabId }, files: ["observer.js", "auto-start.js"],
    });
  }).catch(() => {});
});
restoreSettings();

let nativeGrant: { grant: YouTubeGrant; expires: number } | null = null;
let discovery: Promise<YouTubeGrant | null> | null = null;

async function getNativeGrant(refresh = false): Promise<YouTubeGrant | null> {
  if (!refresh && nativeGrant && Date.now() < nativeGrant.expires) return nativeGrant.grant;
  discovery ??= chrome.runtime.sendNativeMessage("io.mediamark.youtube", { kind: "youtube_grant" })
    .then(response => {
      const grant = response?.ready ? response.grant : undefined;
      if (!grant || grant.extension_id !== chrome.runtime.id) {
        nativeGrant = null;
        return null;
      }
      nativeGrant = { grant, expires: Date.now() + 12000 };
      return grant;
    }).catch(() => {
      nativeGrant = null;
      return null;
    }).finally(() => { discovery = null; });
  return discovery;
}

function isObservation(value: unknown): value is YouTubeObservation {
  if (typeof value !== "object" || !value) return false;
  const observation = value as YouTubeObservation;
  return observation.kind === "youtube-observation" &&
    typeof observation.video === "string" && /^[\w-]{11}$/.test(observation.video) &&
    ["snapshot", "play", "pause", "seek", "heartbeat", "disconnect"].includes(observation.event);
}

// Chrome serializes this function into the page. Return only labels for the observed video.
function readPlayerLabels(videoId: string): PlayerLabels | undefined {
  type PlayerData = {
    videoDetails?: { videoId?: string; shortDescription?: unknown };
    microformat?: { playerMicroformatRenderer?: { category?: unknown } };
  };
  const page = new URL(location.href);
  const ids = page.searchParams.getAll("v");
  if (page.origin !== "https://www.youtube.com" || page.pathname !== "/watch" ||
      ids.length !== 1 || ids[0] !== videoId) return;
  const watch = document.querySelector("ytd-watch-flexy[video-id]");
  if (watch?.getAttribute("video-id") !== videoId) return;
  const player = watch.querySelector("#movie_player") as (Element & {
    getPlayerResponse?: () => PlayerData | undefined;
  }) | null;
  if (player?.matches(".ad-showing, .ad-interrupting")) return;
  let current: PlayerData | undefined;
  try { current = player?.getPlayerResponse?.(); } catch { /* The initial response may still be usable. */ }
  const initial = (window as Window & { ytInitialPlayerResponse?: PlayerData }).ytInitialPlayerResponse;
  for (const response of [current, initial]) {
    if (response?.videoDetails?.videoId !== videoId) continue;
    const category = response.microformat?.playerMicroformatRenderer?.category;
    const description = response.videoDetails.shortDescription;
    const labels = {
      category: typeof category === "string" && category.length <= 256 ? category : undefined,
      description: typeof description === "string" ? description.slice(0, 400) : undefined,
    };
    if (labels.category || labels.description) return labels;
  }
}

const playerMetadata = new Map<string, PlayerLabels>();

async function labelsFor(tabId: number, videoId: string): Promise<PlayerLabels> {
  const cached = playerMetadata.get(videoId);
  if (cached) return cached;
  const [result] = await chrome.scripting.executeScript({
    target: { tabId }, world: "MAIN", func: readPlayerLabels, args: [videoId],
  }).catch(() => []);
  if (!result?.result || typeof result.result !== "object") return {};
  const resultLabels = result.result as PlayerLabels;
  const labels = {
    category: typeof resultLabels.category === "string" ? resultLabels.category.slice(0, 256) : undefined,
    description: typeof resultLabels.description === "string" ? resultLabels.description.slice(0, 400) : undefined,
  };
  if (!labels.category && !labels.description) return {};
  const oldest = playerMetadata.keys().next().value;
  if (playerMetadata.size >= 128 && oldest !== undefined) playerMetadata.delete(oldest);
  playerMetadata.set(videoId, labels);
  return labels;
}

async function write(observation: YouTubeObservation, tabId: number): Promise<boolean | "reset"> {
  const automatic = observation.lease === "native";
  if (automatic) {
    await settings;
    const allowed = observation.event === "disconnect" ? await chrome.permissions.contains(access) : await trackingEnabled();
    if (!allowed) return false;
  }
  const manual = automatic ? undefined : (await chrome.storage.session.get("youtubeGrant")).youtubeGrant;
  const youtubeGrant = automatic ? await getNativeGrant() :
    manual?.lease === observation.lease ? manual : null;
  if (!youtubeGrant || youtubeGrant.extension_id !== chrome.runtime.id) return false;
  const body = JSON.stringify({
    schema_version: 1,
    source: "youtube",
    source_item_key: observation.video,
    device_id: youtubeGrant.device_id,
    connector_instance_id: youtubeGrant.connector_instance_id,
    event_id: observation.eventId,
    session_id: observation.session,
    sequence: observation.sequence,
    observed_monotonic_ms: observation.elapsed,
    occurred_at: observation.occurred,
    event_type: observation.event,
    observed_state: observation.state,
    position_ms: observation.position,
    duration_ms: observation.duration,
    playback_rate: observation.rate,
    reason: observation.event === "snapshot" ? "startup" :
      observation.event === "disconnect" ? "connection_lost" : "observed",
  });
  const player = observation.event === "disconnect" ? {} : await labelsFor(tabId, observation.video);
  const category = observation.category || player.category;
  const labels = Object.fromEntries(Object.entries({
    title: observation.title, channel: observation.channel, category, description: player.description,
  }).map(([field, value]) => {
    return [field, typeof value === "string"
      ? [...value.replace(/[\p{Cc}\p{Cf}\p{Cs}]/gu, " ").replace(/\s+/g, " ").trim()].slice(0, field === "description" ? 160 : 256).join("") : ""];
  }));
  let status = await sendPlaybackEvent(youtubeGrant.port, youtubeGrant.token, body, labels).catch(() => 0);
  if (automatic && (status === 0 || status === 401 || status === 403)) {
    nativeGrant = null;
    const fresh = await getNativeGrant();
    if (!fresh) return false;
    if (fresh.token !== youtubeGrant.token || fresh.port !== youtubeGrant.port) return "reset";
    if (status === 0) status = await sendPlaybackEvent(fresh.port, fresh.token, body, labels).catch(() => 0);
  } else if (!automatic && status === 0) {
    const latest = (await chrome.storage.session.get("youtubeGrant")).youtubeGrant;
    if (latest?.lease !== observation.lease) return false;
    status = await sendPlaybackEvent(youtubeGrant.port, youtubeGrant.token, body, labels).catch(() => 0);
  }
  if (automatic && status === 409) return "reset";
  return status === 201 || status === 200;
}

chrome.runtime.onMessage.addListener((value, sender, reply) => {
  if (sender.id === chrome.runtime.id && sender.url === chrome.runtime.getURL("popup.html")) {
    if (value === "youtube-connection-status") {
      void getNativeGrant(true).then(grant => reply(grant !== null), () => reply(false));
      return true;
    }
    if (value === "youtube-tracking-enabled") {
      void settings.then(trackingEnabled).then(reply, () => reply(false));
      return true;
    }
    if (value === "youtube-enable" || value === "youtube-pause") {
      const enable = value === "youtube-enable";
      void changeSettings(async () => {
        if (enable) {
          if (!await chrome.permissions.contains(access)) throw new Error("Chrome permissions missing");
          if (!await isRegistered()) await registerObserver();
          await chrome.storage.local.set({ youtubeTrackingEnabled: true });
        } else {
          await chrome.storage.local.set({ youtubeTrackingEnabled: false });
          if (await isRegistered()) await chrome.scripting.unregisterContentScripts(registrationFilter);
        }
      }).then(() => reply(true), () => reply(false));
      return true;
    }
  }
  if (sender.id !== chrome.runtime.id || sender.frameId !== 0 || sender.tab?.id === undefined ||
      !sender.url || new URL(sender.url).origin !== "https://www.youtube.com" ||
      !isObservation(value)) return false;
  void write(value, sender.tab.id).then(reply, () => reply(false));
  return true;
});
