import { episodeSite } from "./site-origin.js";
import { prepareEpisodeCover } from "./episode-cover.js";
import { writeEpisode, writeEpisodeCover } from "./episode-writer.js";

type Site = NonNullable<ReturnType<typeof episodeSite>>;
type Bookmark = {
  key: string; host: string; label: string; position: number; duration: number; desktopSaved?: boolean; pageKey?: string;
};
type SiteStorage = {
  automaticPlayers?: boolean;
  episodeSiteBookmarks?: Bookmark[]; episodeSiteHosts?: string[]; episodePlayerHosts?: Record<string, string>;
  episodeNestedPlayerSites?: string[]; episodePlayerPaths?: Record<string, string[][]>;
};
type Sender = {
  id?: string; url?: string; origin?: string; frameId?: number;
  tab?: { id?: number; url?: string; title?: string };
};
type Reply = (result: unknown) => void;
type ContentRegistration = {
  id: string; matches: string[]; js: string[]; runAt: string;
  persistAcrossSessions: boolean; allFrames: boolean; matchOriginAsFallback: boolean;
};
const chrome = (globalThis as typeof globalThis & { chrome: {
  runtime: {
    id: string;
    getURL(path: string): string;
    onInstalled: { addListener(listener: () => void): void };
    onStartup: { addListener(listener: () => void): void };
    onMessage: { addListener(listener: (message: unknown, sender: Sender, reply: Reply) => boolean): void };
  };
  tabs: {
    get(id: number): Promise<{ url?: string }>;
    sendMessage(id: number, message: object): Promise<unknown>;
    query(filter: { url: string }): Promise<{ id?: number }[]>;
    onUpdated: { addListener(listener: (
      id: number, change: { status?: string }, tab: { url?: string },
    ) => void): void };
  };
  permissions: {
    contains(access: { origins: string[] }): Promise<boolean>;
    onRemoved: { addListener(listener: () => void): void };
  };
  scripting: {
    getRegisteredContentScripts(filter: { ids: string[] }): Promise<Partial<ContentRegistration>[]>;
    registerContentScripts(scripts: ContentRegistration[]): Promise<void>;
    updateContentScripts(scripts: ContentRegistration[]): Promise<void>;
    unregisterContentScripts(filter: { ids: string[] }): Promise<void>;
    executeScript(options: { target: { tabId: number; allFrames?: boolean }; files: string[] }): Promise<unknown>;
    executeScript(options: { target: { tabId: number }; func: () => string | null }): Promise<{ result?: string | null }[]>;
    executeScript(options: { target: { tabId: number }; func: (page: string) => string | null;
      args: [string] }): Promise<{ result?: string | null }[]>;
  };
  storage: { local: {
    get(key: string): Promise<SiteStorage>;
    set(values: SiteStorage): Promise<void>;
  } };
} }).chrome;

const storageKey = "episodeSiteBookmarks";
const hostsKey = "episodeSiteHosts";
const episodeMarker = /\b(?:s\d{1,3}\s*e\d{1,4}|(?:episode|ep\.?)\s*\d{1,4})\b/i;
const coverAttempts = new Map<string, number>();
let pending: Promise<void> = Promise.resolve();

function hasUniversalGrant() {
  return chrome.permissions.contains({ origins: ["https://*/*"] });
}

async function automaticPlayers() {
  return (await chrome.storage.local.get("automaticPlayers")).automaticPlayers === true && await hasUniversalGrant();
}

chrome.permissions.onRemoved.addListener(() => {
  pending = pending.then(async () => {
    if (!await hasUniversalGrant()) await chrome.storage.local.set({ automaticPlayers: false });
    const retained: string[] = [];
    for (const host of await hosts()) {
      const site = episodeSite("https://" + host);
      if (!site) continue;
      if (await allowed(site)) retained.push(host);
      else if (await registered(site)) await chrome.scripting.unregisterContentScripts({ ids: [site.id] });
    }
    await chrome.storage.local.set({ episodeSiteHosts: retained });
  }).catch(() => {});
});

function restoreSites() {
  pending = pending.then(async () => {
    for (const host of await hosts()) {
      const site = episodeSite("https://" + host);
      if (!site || !await allowed(site)) continue;
      await register(site);
      for (const host of new Set((await playerPaths(site)).flat())) {
        const player = episodeSite("https://" + host);
        if (player && await allowed(player)) await register(player);
      }
      for (const tab of await chrome.tabs.query({ url: site.match })) {
        if (tab.id !== undefined) await inject(site, tab.id).catch(() => {});
      }
    }
  }).catch(() => {});
}

chrome.runtime.onStartup.addListener(restoreSites);
chrome.runtime.onInstalled.addListener(restoreSites);
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status !== "complete") return;
  const site = episodeSite(tab.url);
  if (!site) return;
  pending = pending.then(async () => {
    if (!(await hosts()).includes(site.host) || !await allowed(site)) return;
    await register(site);
    await inject(site, tabId);
  }).catch(() => {});
});

async function registered(site: Site) {
  return (await chrome.scripting.getRegisteredContentScripts({ ids: [site.id] })).length === 1;
}

function allowed(site: Site) {
  return chrome.permissions.contains({ origins: [site.match] });
}

async function hosts() {
  return (await chrome.storage.local.get(hostsKey)).episodeSiteHosts ?? [];
}

async function register(site: Site) {
  const [existing] = await chrome.scripting.getRegisteredContentScripts({ ids: [site.id] });
  const registration: ContentRegistration = {
    id: site.id, matches: [site.match], js: ["site-observer.js"], runAt: "document_start",
    persistAcrossSessions: true, allFrames: true, matchOriginAsFallback: true,
  };
  if (!existing) await chrome.scripting.registerContentScripts([registration]);
  else if (!existing.allFrames || !existing.matchOriginAsFallback) {
    await chrome.scripting.updateContentScripts([registration]);
  }
}

async function inject(site: Site, tabId: number) {
  if (episodeSite((await chrome.tabs.get(tabId)).url)?.origin === site.origin) {
    // Chromium can reject a multi-frame injection if one frame is inaccessible.
    await chrome.scripting.executeScript({ target: { tabId }, files: ["site-observer.js"] });
    if ((await playerPaths(site)).length || await automaticPlayers()) {
      await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, files: ["site-observer.js"] })
        .catch(() => {});
    }
  }
}

async function allPlayerPaths() {
  const saved = (await chrome.storage.local.get("episodePlayerPaths")).episodePlayerPaths;
  if (saved) return saved;
  // Import the single-host and nested grants from extension 0.3.15 once.
  const old = (await chrome.storage.local.get("episodePlayerHosts")).episodePlayerHosts ?? {};
  const nested = (await chrome.storage.local.get("episodeNestedPlayerSites")).episodeNestedPlayerSites ?? [];
  const paths: Record<string, string[][]> = {};
  for (const [host, player] of Object.entries(old)) {
    paths[host] = [[player]];
    if (player === "www.blogger.com" && nested.includes(host)) {
      paths[host].push([player, "youtube.googleapis.com"]);
    }
  }
  await chrome.storage.local.set({ episodePlayerPaths: paths });
  return paths;
}

async function playerPaths(site: Site) {
  return (await allPlayerPaths())[site.host] ?? [];
}

function samePath(left: string[], right: string[]) {
  return left.length === right.length && left.every((host, index) => host === right[index]);
}

// Each approved frame reports only the origin of its dominant child.
async function nextPlayer(site: Site, tabId: number, requestedHost?: string) {
  const paths = await playerPaths(site);
  const path: string[] = [];
  let parent = site;
  while (path.length < 6) {
    const origin = await chrome.tabs.sendMessage(tabId, {
      kind: "episode-player-probe", origin: parent.origin,
    }).catch(() => null);
    if (typeof origin !== "string") return null;
    const child = episodeSite(origin);
    if (!child || child.host === site.host || path.includes(child.host)) return null;
    path.push(child.host);
    if (child.host === requestedHost || !paths.some(saved => samePath(saved, path)) || !await allowed(child)) {
      return { child, path };
    }
    parent = child;
  }
  return null;
}

async function approvedPlayer(site: Site, origin: string, ancestors: unknown, tabId: number) {
  if (!Array.isArray(ancestors) || ancestors.at(-1) !== site.origin) return false;
  const origins = [...ancestors].reverse().concat(origin);
  const chain = origins.filter((host, index) => index > 0 && host !== origins[index - 1]);
  if (chain.length > 6 || new Set(chain).size !== chain.length || chain.includes(site.origin)) return false;
  if (await automaticPlayers()) {
    // Follow the visible player in this tab. A broad grant never permanently
    // adds a server to the list of manually trusted player paths.
    let parent = site.origin;
    for (const child of chain) {
      if (typeof child !== "string" || episodeSite(child)?.origin !== child) return false;
      const visible = await chrome.tabs.sendMessage(tabId, {
        kind: "episode-player-probe", origin: parent,
      }).catch(() => null);
      if (visible !== child) return false;
      parent = child;
    }
    return true;
  }
  for (const path of await playerPaths(site)) {
    if (!samePath(path.map(host => "https://" + host), chain)) continue;
    const grants = await Promise.all(path.map(host => chrome.permissions.contains({ origins: ["https://" + host + "/*"] })));
    if (grants.every(Boolean)) return true;
  }
  return false;
}

function episodePathLabel(url: string) {
  const segment = new URL(url).pathname.split("/").filter(Boolean).at(-1);
  if (!segment || !/^[a-z0-9-]{1,180}$/i.test(segment)) return null;
  const title = segment.replace(/-/g, " ").replace(/\s+/g, " ").trim();
  return episodeMarker.test(title) && /[a-z]/i.test(title.replace(episodeMarker, ""))
    ? title[0].toUpperCase() + title.slice(1) : null;
}

// Keep the site's spelling and suffix so a fresh load and Next produce the
// same bookmark key. Only explicit, unambiguous route markers override text.
function routeLabel(path: string, label: string) {
  const words = path.replace(/[-_./]+/g, " ");
  const markers = [...words.matchAll(/\b(?:s(\d{1,3})\s*e|(?:season\s*(\d{1,3})\s*)?ep(?:isode)?\s*)(\d{1,4})\b/gi)];
  if (markers.length !== 1) return label;
  const [, compact, full, number] = markers[0];
  const season = compact ?? full;
  const pattern = /\b(?:s(\d{1,3})\s*e|(?:season\s*(\d{1,3})\s*)?ep(?:isode)?\.?\s*)(\d{1,4})\b/i;
  return label.replace(pattern, (text: string, short, long, old) => {
    const update = (previous: string, next: string) =>
      Number(previous) === Number(next) ? previous : String(Number(next)).padStart(previous.startsWith("0") ? previous.length : 1, "0");
    const episode = text.slice(0, -old.length) + update(old, number);
    if (!season) return episode;
    if (!short && !long) return `Season ${season} ${episode}`;
    return episode.replace(/\d+/, previous => update(previous, season));
  });
}

async function episodeContext(sender: Sender, ancestors: unknown) {
  // sender.url may still describe the original document after pushState.
  const topUrl = sender.tab?.url;
  const site = episodeSite(topUrl);
  if (!site || !topUrl || !(await hosts()).includes(site.host) || !await allowed(site)) return null;
  const senderOrigin = sender.origin ?? (sender.url && new URL(sender.url).origin);
  if (senderOrigin === site.origin) return { site, topUrl, label: null };
  if (!senderOrigin || sender.tab?.id === undefined ||
      !await approvedPlayer(site, senderOrigin, ancestors, sender.tab.id)) return null;
  const title = sender.tab?.title?.replace(/[\p{Cc}\p{Cf}\p{Cs}]/gu, " ").replace(/\s+/g, " ").trim();
  let label = title && title.length <= 180 && episodeMarker.test(title) &&
    /\p{L}/u.test(title.replace(episodeMarker, "")) ? title : episodePathLabel(topUrl);
  if (!label && sender.tab?.id !== undefined) {
    const heading = await chrome.tabs.sendMessage(sender.tab.id, { kind: "episode-page-label" }).catch(() => null);
    if (typeof heading === "string" && episodeMarker.test(heading)) label = heading;
  }
  return label ? { site, topUrl, label } : null;
}

async function bookmarks() {
  return (await chrome.storage.local.get(storageKey)).episodeSiteBookmarks ?? [];
}

async function digestKey(value: string) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
}

async function popupAction(kind: string, tabId: number, host: unknown, playerHost: unknown) {
  const { url } = await chrome.tabs.get(tabId);
  const site = episodeSite(url);
  if (!site || !url || site.host !== host) return false;
  if (kind === "episode-auto-on" || kind === "episode-auto-off") {
    const enabled = kind === "episode-auto-on";
    if (enabled && !await hasUniversalGrant()) return false;
    await chrome.storage.local.set({ automaticPlayers: enabled });
    if (enabled) restoreSites();
    return true;
  }
  const tracked = await hosts();
  if (kind === "episode-site-status") {
    const automatic = await automaticPlayers();
    const tracking = tracked.includes(site.host) && await allowed(site);
    let player: string | undefined;
    if (tracking) {
      await register(site);
      await inject(site, tabId).catch(() => {});
      if (!automatic) player = (await nextPlayer(site, tabId))?.child.host;
    }
    const rows = await bookmarks();
    const pageKey = await digestKey(JSON.stringify([host, new URL(url).pathname]));
    const latest = tracking ? rows.find(row => row.host === site.host && row.pageKey === pageKey) : null;
    return { tracking, automatic, player, latest: latest ?? null };
  }
  if (kind === "episode-player-start") {
    if (!tracked.includes(site.host) || !await allowed(site)) return false;
    if (typeof playerHost !== "string") return false;
    const candidate = await nextPlayer(site, tabId, playerHost);
    if (!candidate || candidate.child.host !== playerHost || !await allowed(candidate.child)) return false;
    const links = await allPlayerPaths();
    const paths = links[site.host] ?? [];
    if (!paths.some(saved => samePath(saved, candidate.path))) {
      if (paths.length >= 32) return false;
      links[site.host] = [...paths, candidate.path];
    }
    await register(candidate.child);
    await chrome.storage.local.set({ episodePlayerPaths: links });
    await inject(site, tabId).catch(() => {});
    return true;
  }
  if (kind === "episode-site-stop") {
    const remaining = tracked.filter(value => value !== site.host);
    const links = await allPlayerPaths();
    const removed = new Set([site.host, ...(links[site.host] ?? []).flat()]);
    delete links[site.host];
    await chrome.storage.local.set({ episodeSiteHosts: remaining, episodePlayerPaths: links });
    const retained = new Set([...remaining, ...Object.values(links).flat(2)]);
    for (const host of removed) {
      const player = episodeSite("https://" + host);
      if (player && !retained.has(host) && await registered(player)) {
        await chrome.scripting.unregisterContentScripts({ ids: [player.id] });
      }
    }
    return true;
  }
  if (kind !== "episode-site-start" || !await allowed(site)) return false;
  if (!tracked.includes(site.host) && tracked.length >= 32) return false;
  await register(site);
  if (!tracked.includes(site.host)) {
    await chrome.storage.local.set({ episodeSiteHosts: [...tracked, site.host] });
  }
  await inject(site, tabId).catch(() => {});
  return true;
}

async function saveCover(site: Site, tabId: number, page: string, key: string) {
  if ((coverAttempts.get(key) ?? 0) > Date.now()) return;
  coverAttempts.delete(key);
  const oldest = coverAttempts.keys().next().value;
  if (coverAttempts.size >= 256 && oldest !== undefined) coverAttempts.delete(oldest);
  coverAttempts.set(key, Date.now() + 60_000);
  const [entry] = await chrome.scripting.executeScript({
    target: { tabId }, args: [page], func: (expected: string) => {
      if (location.href !== expected) return null;
      const images: { source: string; weight: number }[] = [];
      for (const element of document.querySelectorAll("main img[itemprop='image']")) {
        if (element instanceof HTMLImageElement) {
          images.push({ source: element.currentSrc || element.src, weight: 3 });
        }
      }
      let social: { source: string; width: number; height: number } | null = null;
      function addSocial() {
        if (social) images.push({
          source: social.source,
          weight: social.width > 0 && social.height >= social.width * 1.2 ? 2 : 0,
        });
      }
      for (const meta of document.querySelectorAll<HTMLMetaElement>("meta[property^='og:image']")) {
        const property = meta.getAttribute("property");
        if (property === "og:image" || property === "og:image:url") {
          addSocial();
          social = { source: meta.content, width: 0, height: 0 };
        } else if (social && property === "og:image:width") {
          social.width = Number(meta.content);
        } else if (social && property === "og:image:height") {
          social.height = Number(meta.content);
        }
      }
      addSocial();
      for (const meta of document.querySelectorAll<HTMLMetaElement>("meta[name='twitter:image']")) {
        images.push({ source: meta.content, weight: 1 });
      }
      for (const { source } of images.sort((first, second) => second.weight - first.weight)) {
        if (!source) continue;
        try {
          const image = new URL(source, document.baseURI);
          if (/\b(?:favicon|logo|site-icon)\b/i.test(image.pathname)) continue;
          if (image.origin === location.origin && image.protocol === "https:") return image.href;
        } catch { /* Ignore malformed artwork metadata. */ }
      }
      return null;
    },
  });
  const cover = entry?.result ? await prepareEpisodeCover(entry.result, site.origin) : null;
  if (cover && await writeEpisodeCover(key, cover)) coverAttempts.set(key, Date.now() + 3_600_000);
}

async function save(site: Site, tabId: number, senderUrl: string, message: Record<string, unknown>) {
  const { label, position, duration } = message;
  if (typeof label !== "string" || label.length > 180 || label !== label.trim() ||
      /[\p{Cc}\p{Cf}\p{Cs}]/u.test(label) ||
      !episodeMarker.test(label) ||
      typeof position !== "number" || !Number.isSafeInteger(position) || position <= 0 ||
      typeof duration !== "number" || !Number.isSafeInteger(duration) || duration < 300_000 ||
      duration > 43_200_000 || position > duration ||
      !(await hosts()).includes(site.host) || !await allowed(site)) return false;
  const path = new URL(senderUrl).pathname;
  if (path.length > 1024) return false;
  const fingerprint = JSON.stringify([site.host, path, label.toLowerCase()]);
  const key = await digestKey(fingerprint);
  const pageKey = await digestKey(JSON.stringify([site.host, path]));
  // Preserve existing source keys while removing site branding from display labels.
  const display = label.replace(/^watch\s+(?=.+\s(?:episode|ep\.?|s\d+e)\s*\d+.*\s[|–—-]\s.+$)/i, "");
  const bookmark = { key, host: site.host, label: display, position, duration };
  const local = { ...bookmark, pageKey };
  const pagePath = /^\/[a-z0-9._~-][a-z0-9._~/-]{0,1022}$/i.test(path) ? path : undefined;
  const rows = await bookmarks();
  const recent = rows.filter(row => row.key !== key).slice(0, 249);
  await chrome.storage.local.set({ episodeSiteBookmarks: [local, ...recent] });
  if (await chrome.permissions.contains({ origins: ["http://127.0.0.1/*"] }) &&
      await writeEpisode({ ...bookmark, pagePath }).catch(() => false)) {
    await chrome.storage.local.set({
      episodeSiteBookmarks: [{ ...local, desktopSaved: true }, ...recent],
    });
    await saveCover(site, tabId, senderUrl, site.host + ":" + key).catch(() => {});
  }
  return true;
}

chrome.runtime.onMessage.addListener((value, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !sender.url || !value || typeof value !== "object") return false;
  const message = value as Record<string, unknown>;
  let action: () => Promise<unknown>;
  if (sender.url === chrome.runtime.getURL("popup.html") && typeof message.kind === "string" &&
      ["episode-site-status", "episode-site-start", "episode-site-stop", "episode-player-start",
        "episode-auto-on", "episode-auto-off"].includes(message.kind) &&
      typeof message.tabId === "number" && Number.isSafeInteger(message.tabId)) {
    const { kind, tabId, host, playerHost } = message;
    action = () => popupAction(kind, tabId, host, playerHost);
  } else if (sender.tab?.id !== undefined && sender.frameId !== undefined &&
      (message.kind === "episode-site-sample" || message.kind === "episode-site-context" ||
        message.kind === "episode-frame-loaded")) {
    const tabId = sender.tab.id;
    action = async () => {
      const context = await episodeContext(sender, message.ancestors);
      if (!context) return false;
      if (message.kind === "episode-frame-loaded") {
        if (!await automaticPlayers()) return false;
        await inject(context.site, tabId);
        return true;
      }
      let resumeMs = Number(/^#mediamark=(\d{1,8})$/.exec(new URL(context.topUrl).hash)?.[1] ?? 0);
      // The approved top document sees the launch fragment at document_start,
      // even when site scripts strip it before the player frame is created.
      if (context.label && !resumeMs) {
        const target = await chrome.tabs.sendMessage(tabId, { kind: "episode-resume-target" }).catch(() => null);
        if (typeof target === "string" && /^\d{1,8}$/.test(target)) resumeMs = Number(target);
      }
      const path = new URL(context.topUrl).pathname;
      if (message.kind === "episode-site-context") return { label: context.label, resumeMs, path };
      if (message.path !== path || typeof message.label !== "string") return false;
      const label = routeLabel(path, context.label ?? message.label);
      if (resumeMs && context.label) {
        await chrome.tabs.sendMessage(tabId, { kind: "episode-resumed" }).catch(() => null);
      }
      return save(context.site, tabId, context.topUrl, { ...message, label });
    };
  } else {
    return false;
  }
  const result = pending.then(action);
  pending = result.then(() => {}, () => {});
  void result.then(reply, () => reply(false));
  return true;
});
