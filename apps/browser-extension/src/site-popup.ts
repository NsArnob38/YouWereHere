import { episodeSite } from "./site-origin.js";

type SiteStatus = {
  tracking: boolean;
  automatic: boolean;
  player?: string;
  latest: { label: string; position: number; desktopSaved?: boolean } | null;
};
const chrome = (globalThis as typeof globalThis & { chrome: {
  tabs: {
    query(filter: { active: true; currentWindow: true }): Promise<{ id?: number; url?: string }[]>;
  };
  permissions: {
    contains(access: { origins: string[] }): Promise<boolean>;
    request(access: { origins: string[] }): Promise<boolean>;
    remove(access: { origins: string[] }): Promise<boolean>;
  };
  runtime: { sendMessage(message: object): Promise<SiteStatus | boolean> };
} }).chrome;

const panel = document.querySelector<HTMLElement>("#episode-site")!;
const heading = document.querySelector<HTMLElement>("#episode-site-heading")!;
const toggle = document.querySelector<HTMLButtonElement>("#episode-site-toggle")!;
const info = document.querySelector<HTMLElement>("#episode-site-status")!;
const desktop = document.querySelector<HTMLButtonElement>("#episode-site-desktop")!;
const playerAccess = document.querySelector<HTMLButtonElement>("#episode-player-access")!;
const automaticPlayers = document.querySelector<HTMLButtonElement>("#automatic-players")!;
const allHttps = { origins: ["https://*/*"] };
const loopback = "http://127.0.0.1/*";

async function showSite() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const site = episodeSite(tab?.url);
  if (!site || tab?.id === undefined) return;
  const tabId = tab.id;
  const request = (kind: string, playerHost?: string) =>
    chrome.runtime.sendMessage({ kind, tabId, host: site.host, playerHost });
  heading.textContent = site.host;
  panel.hidden = false;
  let tracking = false;
  let automatic = false;
  let playerHost: string | undefined;
  async function refresh() {
    const result = await request("episode-site-status");
    if (typeof result !== "object" || result === null) throw new Error("Site status unavailable");
    tracking = result.tracking;
    automatic = result.automatic;
    automaticPlayers.textContent = automatic ? "Disable automatic player access" : "Enable automatic player access";
    automaticPlayers.disabled = false;
    playerHost = result.player;
    playerAccess.hidden = !playerHost;
    if (playerHost) playerAccess.textContent = "Allow player on " + playerHost;
    toggle.textContent = tracking ? "Stop tracking this site" : "Track this site";
    desktop.hidden = !tracking || await chrome.permissions.contains({ origins: [loopback] });
    if (playerHost) {
      info.textContent = "This site uses an embedded player. Allow its host once to save your position.";
    } else if (result.latest) {
      const seconds = Math.floor(result.latest.position / 1000);
      const timestamp = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
      const location = result.latest.desktopSaved ? "Saved in MediaMark" : "Saved in browser only";
      info.textContent = location + " · " + result.latest.label + " · " + timestamp;
    } else {
      info.textContent = tracking ? "No save confirmed for this page yet. Progress saves automatically during playback."
        : "Save progress for labeled episodes on this site.";
    }
  }

  await refresh();
  toggle.disabled = false;
  automaticPlayers.addEventListener("click", async () => {
    automaticPlayers.disabled = true;
    toggle.disabled = true;
    try {
      if (automatic) {
        if (!await request("episode-auto-off")) throw new Error();
        await chrome.permissions.remove(allHttps);
      } else {
        if (!await chrome.permissions.request({ origins: [...allHttps.origins, loopback] })) {
          info.textContent = "Permission declined. You can still approve individual players.";
          return;
        }
        if (!await request("episode-auto-on")) throw new Error();
      }
      await refresh();
    } catch {
      info.textContent = "Check MediaMark’s site permissions in your browser and reopen this popup.";
    } finally {
      automaticPlayers.disabled = false;
      toggle.disabled = false;
    }
  });
  playerAccess.addEventListener("click", async () => {
    if (!playerHost) return;
    const host = playerHost;
    playerAccess.disabled = true;
    try {
      if (!await chrome.permissions.request({ origins: ["https://" + host + "/*"] })) {
        info.textContent = "Chrome player access was declined.";
        return;
      }
      if (!await request("episode-player-start", host)) throw new Error("Player changed");
      await refresh();
    } catch {
      info.textContent = "Could not connect to the embedded player.";
    } finally {
      playerAccess.disabled = false;
    }
  });
  desktop.addEventListener("click", async () => {
    desktop.disabled = true;
    try {
      if (await chrome.permissions.request({ origins: [loopback] })) {
        desktop.hidden = true;
        info.textContent = "Your next playback update will try to save in MediaMark.";
      }
    } catch {
      info.textContent = "Chrome could not grant access to MediaMark.";
    } finally {
      desktop.disabled = false;
    }
  });
  toggle.addEventListener("click", async () => {
    toggle.disabled = true;
    const access = { origins: [site.match] };
    try {
      if (tracking) {
        if (!await request("episode-site-stop")) throw new Error("Stop failed");
        if (!automatic && !await chrome.permissions.remove(access).catch(() => false)) {
          await refresh();
          info.textContent = "Tracking stopped. You can remove remaining site access in Chrome.";
          return;
        }
      } else {
        // Chrome requires the permission request to start in the click handler.
        if (!automatic && !await chrome.permissions.request({ origins: [site.match, loopback] })) {
          info.textContent = "Chrome site access was declined.";
          return;
        }
        if (!await request("episode-site-start")) throw new Error("Start failed");
      }
      await refresh();
    } catch {
      info.textContent = "Could not change tracking. Reopen this popup and try again.";
    } finally {
      toggle.disabled = false;
    }
  });
}

void showSite().catch(() => { info.textContent = "Could not check site tracking."; });
