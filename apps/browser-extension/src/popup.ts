(() => {
  type Tab = { id?: number; url?: string };
  type Injection = { target: { tabId: number } } & (
    { files: string[] } | { func: (enabled: boolean) => boolean; args: [boolean] }
  );
  const chrome = (globalThis as typeof globalThis & { chrome: {
    tabs: { query(query: { active?: true; currentWindow?: true; url?: string }): Promise<Tab[]> };
    runtime: { id: string; sendMessage(value: string): Promise<boolean> };
    permissions: {
      request(value: { origins: string[] }): Promise<boolean>;
      contains(value: { origins: string[] }): Promise<boolean>;
      onAdded: { addListener(listener: () => void): void };
      onRemoved: { addListener(listener: () => void): void };
    };
    scripting: {
      executeScript(injection: Injection): Promise<{ result?: unknown }[]>;
    };
  } }).chrome;
  const youtube = "https://www.youtube.com/*";
  const permissions = { origins: [youtube, "http://127.0.0.1/*"] };
  const status = document.querySelector<HTMLParagraphElement>("#status")!;
  const automatic = document.querySelector<HTMLButtonElement>("#automatic")!;
  const state = document.querySelector<HTMLParagraphElement>("#connection-state")!;
  const detail = document.querySelector<HTMLParagraphElement>("#connection-detail")!;
  document.querySelector<HTMLInputElement>("#extension-id")!.value = chrome.runtime.id;

  let enabled = false;
  let hasPermissions = false;
  let revision = 0;
  let refreshing = false;
  const update = () => {
    automatic.textContent = enabled ? "Pause automatic tracking" : "Enable automatic tracking";
    automatic.dataset.enabled = String(enabled);
  };
  function showConnection(value: string, heading: string, description: string) {
    state.dataset.state = value;
    if (state.textContent !== heading) state.textContent = heading;
    if (detail.textContent !== description) detail.textContent = description;
  }
  async function refreshConnection() {
    if (refreshing) return;
    if (!enabled) {
      showConnection("off", "Tracking off", "Enable tracking to save your place on YouTube.");
      return;
    }
    refreshing = true;
    const owner = revision;
    const connected = await chrome.runtime.sendMessage("youtube-connection-status").catch(() => false);
    refreshing = false;
    if (revision !== owner) {
      void refreshConnection();
      return;
    }
    if (connected) {
      showConnection("ready", "Connected to MediaMark", "Ready to save your place on YouTube.");
    } else {
      showConnection("waiting", "Waiting for MediaMark", "Open the desktop app. If it is already open, check its YouTube connection.");
    }
  }
  function readPermissions() { return chrome.permissions.contains(permissions); }
  function permissionChanged() {
    void readPermissions().then(allowed => {
      hasPermissions = allowed;
      return chrome.runtime.sendMessage("youtube-tracking-enabled");
    }).then(saved => {
      if (automatic.disabled) return;
      enabled = saved === true;
      revision += 1;
      update();
      void refreshConnection();
    }).catch(() => {});
  }
  chrome.permissions.onAdded.addListener(permissionChanged);
  chrome.permissions.onRemoved.addListener(permissionChanged);

  void Promise.all([chrome.runtime.sendMessage("youtube-tracking-enabled"), readPermissions()]).then(([saved, allowed]) => {
    enabled = saved === true;
    hasPermissions = allowed;
    update();
    automatic.disabled = false;
    void refreshConnection();
    window.setInterval(() => void refreshConnection(), 8000);
  }).catch(() => showConnection("waiting", "Tracking status unavailable", "Reopen this popup to try again."));

  async function setProbe(active: boolean) {
    try {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      const page = tab?.url ? new URL(tab.url) : null;
      if (tab?.id === undefined || page?.origin !== "https://www.youtube.com") {
        status.textContent = "Open a YouTube tab, then try again.";
        return;
      }
      if (enabled) {
        status.textContent = "Pause automatic tracking before switching to the diagnostic probe.";
        return;
      }
      const target = { tabId: tab.id };
      if (active) await chrome.scripting.executeScript({ target, files: ["observer.js"] });
      const [reply] = await chrome.scripting.executeScript({
        target, args: [active],
        func: flag => {
          const world = globalThis as typeof globalThis & { mediaMarkYouTubeProbe?: (on: boolean) => boolean };
          return world.mediaMarkYouTubeProbe?.(flag) ?? false;
        },
      });
      status.textContent = reply?.result === true
        ? "Probe active in this tab. Open the tab’s DevTools console for summaries."
        : "Probe is off in this tab.";
    } catch {
      status.textContent = "Chrome could not access this tab.";
    }
  }

  automatic.addEventListener("click", async () => {
    automatic.disabled = true;
    status.textContent = "";
    revision += 1;
    try {
      if (!enabled) {
        if (!hasPermissions && !await chrome.permissions.request(permissions)) {
          status.textContent = "Chrome permissions were declined.";
          return;
        }
        hasPermissions = true;
        if (!await chrome.runtime.sendMessage("youtube-enable")) throw new Error("Could not enable observer");
        enabled = true;
        for (const tab of await chrome.tabs.query({ url: youtube })) {
          if (tab.id !== undefined) await chrome.scripting.executeScript({
            target: { tabId: tab.id }, files: ["observer.js", "auto-start.js"],
          }).catch(() => {});
        }
      } else {
        if (!await chrome.runtime.sendMessage("youtube-pause")) throw new Error("Could not pause observer");
        enabled = false;
        for (const tab of await chrome.tabs.query({ url: youtube })) {
          if (tab.id !== undefined) await chrome.scripting.executeScript({
            target: { tabId: tab.id }, args: [false],
            func: active => {
              const world = globalThis as typeof globalThis & { mediaMarkYouTubeProbe?: (on: boolean) => boolean };
              return world.mediaMarkYouTubeProbe?.(active) ?? false;
            },
          }).catch(() => {});
        }
      }
    } catch {
      status.textContent = "Could not change Chrome tracking settings.";
      hasPermissions = await readPermissions().catch(() => false);
      enabled = await chrome.runtime.sendMessage("youtube-tracking-enabled").catch(() => enabled);
    } finally {
      update();
      automatic.disabled = false;
      void refreshConnection();
    }
  });
  document.querySelector("#start")?.addEventListener("click", () => void setProbe(true));
  document.querySelector("#stop")?.addEventListener("click", () => void setProbe(false));
})();
