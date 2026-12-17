(() => {
  type Sample = { kind: "episode-site-sample"; label: string; position: number; duration: number; path: string };
  const world = globalThis as typeof globalThis & {
    mediaMarkEpisodeObserver?: boolean;
    chrome: { runtime: {
      id: string;
      sendMessage(sample: (Sample | { kind: "episode-site-context" | "episode-frame-loaded" }) & { ancestors: string[] }): Promise<boolean | { label: string | null; resumeMs?: number; path: string }>;
      onMessage: {
        addListener(listener: (message: { kind?: string; origin?: string }, sender: { id?: string }, reply: (origin: string | null) => void) => void): void;
        removeListener(listener: (message: { kind?: string; origin?: string }, sender: { id?: string }, reply: (origin: string | null) => void) => void): void;
      };
    } };
  };
  if (world.mediaMarkEpisodeObserver) return;
  world.mediaMarkEpisodeObserver = true;

  const marker = /\b(?:s\d{1,3}\s*e\d{1,4}|(?:episode|ep\.?)\s*\d{1,4})\b/i;
  const lifetime = new AbortController();
  const options = { capture: true, signal: lifetime.signal };
  let current: { video: HTMLVideoElement; label: string; page: string; media: string; path: Promise<string | null> } | null = null;
  let last: Sample | null = null;
  let queued: (Omit<Sample, "path"> & { path: Promise<string | null> }) | null = null;
  let sending = false;
  let episodeDocument: Document | null = null;
  try {
    episodeDocument = window.top?.document ?? document;
  } catch {
    // An approved cross-origin player gets its label from the extension worker.
  }
  // The top document watches same-origin players. Only inaccessible frames need
  // their own observer, so a single player never publishes from two contexts.
  if (window !== window.top && episodeDocument) return;
  const ancestors = Array.from(location.ancestorOrigins);
  let embeddedLabel: string | null = null;
  let resumeMs = Number(/^#mediamark=(\d{1,8})$/.exec(location.hash)?.[1] ?? 0);
  const initialPage = location.href;
  const pagePath = location.pathname + location.search;
  let restoring: HTMLVideoElement | null = null;
  let attempts = 0;
  let firstAttempt: number | null = null;
  let nextAttempt = 0;
  let stableSince: number | null = null;

  function pendingResume() {
    return pagePath === location.pathname + location.search &&
      resumeMs > 0 && resumeMs <= 43_200_000 ? resumeMs : 0;
  }

  function clearResume() {
    resumeMs = 0;
    if (location.href === initialPage && /^#mediamark=\d+$/.test(location.hash)) {
      history.replaceState(history.state, "", location.pathname + location.search);
    }
  }

  function episodeLabel() {
    if (!episodeDocument) return embeddedLabel;
    const headings = [...episodeDocument.querySelectorAll("h1")];
    const slug = location.pathname.split("/").filter(Boolean).at(-1);
    const candidates = [
      ...headings.filter(node => node.getClientRects().length).map(node => node.textContent),
      episodeDocument.title,
      episodeDocument.querySelector<HTMLMetaElement>('meta[property="og:title"]')?.content,
      slug && /^[a-z0-9-]{1,180}$/i.test(slug) ? slug.replace(/-/g, " ") : null,
    ];
    for (const value of candidates) {
      const title = value?.replace(/[\p{Cc}\p{Cf}\p{Cs}]/gu, " ").replace(/\s+/g, " ").trim();
      if (title && title.length <= 180 && marker.test(title) && /\p{L}/u.test(title.replace(marker, ""))) return title;
    }
    return null;
  }

  function pageIdentity() {
    return (episodeDocument?.URL ?? "") + "\n" + location.href;
  }

  function candidate(video: HTMLVideoElement) {
    const bounds = video.getBoundingClientRect();
    const style = video.ownerDocument.defaultView?.getComputedStyle(video);
    return bounds.width >= 240 && bounds.height >= 135 && style?.visibility === "visible" &&
      Number.isFinite(video.duration) && video.duration >= 300 && video.duration <= 43_200;
  }

  function playerDocuments(root: Document, depth = 0): Document[] {
    if (depth === 2) return [root];
    const embedded: Document[] = [];
    for (const frame of root.querySelectorAll("iframe")) {
      const box = frame.getBoundingClientRect();
      if (box.width < 240 || box.height < 135 ||
          root.defaultView?.getComputedStyle(frame).visibility !== "visible") continue;
      const child = frame.contentDocument;
      if (child) embedded.push(...playerDocuments(child, depth + 1));
    }
    return [root, ...embedded];
  }

  function activate(target: EventTarget | undefined, allowPaused = false) {
    const label = episodeLabel();
    if (!label) return;
    const players = playerDocuments(document).flatMap(doc => [...doc.querySelectorAll("video")]).filter(candidate);
    if (players.length !== 1) return;
    const [video] = players;
    if ((target !== undefined && video !== target) || !video.currentSrc) return;
    // Discover playing videos only. A paused checkpoint requires a pause or
    // seek observed after opt-in, never a position from before consent.
    const pending = pendingResume();
    if (video.paused && !allowPaused) return;
    if (pending) {
      if (video.paused || allowPaused) return;
      const seconds = pending / 1000;
      if (seconds > video.duration || video.seeking) return;
      const now = performance.now();
      if (restoring !== video) {
        restoring = video;
        stableSince = null;
      }
      // Some players reset to zero shortly after their first successful seek.
      // Keep checkpoints disabled until the target survives startup.
      const offset = video.currentTime - seconds;
      const elapsed = (now - (firstAttempt ?? now)) / 1000;
      if (offset < -0.5 || offset > 1 + Math.max(1, video.playbackRate) * elapsed) {
        stableSince = null;
        if (attempts >= 6 || now < nextAttempt) return;
        nextAttempt = now + 1000;
        firstAttempt ??= now;
        attempts++;
        try { video.currentTime = seconds; } catch { /* Retry on discovery. */ }
        return;
      }
      firstAttempt ??= now;
      stableSince ??= now;
      if (now - stableSince < 1500) return;
      clearResume();
    }
    // Bind the route at playback, before a late pause or seek can arrive on
    // the next episode. A reused embedded player needs a fresh top-page path.
    const path = episodeDocument ? Promise.resolve(location.pathname) :
      world.chrome.runtime.sendMessage({ kind: "episode-site-context", ancestors })
        .then(result => typeof result === "object" && result ? result.path : null)
        .catch(() => null);
    current = { video, label, page: pageIdentity(), media: video.currentSrc, path };
    last = null;
    if (allowPaused || video.paused) capture(video);
  }

  async function deliver() {
    sending = true;
    try {
      while (queued) {
        const sample = queued;
        queued = null;
        const path = await sample.path;
        if (!path) continue;
        const bound = { ...sample, path };
        if (await world.chrome.runtime.sendMessage({ ...bound, ancestors }) === true && current?.path === sample.path) last = bound;
      }
    } catch {
      // A sleeping worker can drop a message without invalidating the tab.
      if (!world.chrome.runtime.id) lifetime.abort();
    } finally {
      sending = false;
    }
  }

  function snapshot(target: EventTarget | undefined) {
    if (!current || (target !== undefined && current.video !== target)) return;
    const { video, label, page, media } = current;
    if (!video.isConnected || page !== pageIdentity() || media !== video.currentSrc ||
        label !== episodeLabel() || !candidate(video)) {
      current = null;
      return;
    }
    const position = Math.min(Math.round(video.currentTime * 1000), Math.round(video.duration * 1000));
    if (!Number.isSafeInteger(position) || position <= 0 || video.seeking) return;
    return { kind: "episode-site-sample" as const, label, position, duration: Math.round(video.duration * 1000), path: current.path };
  }

  function capture(target: EventTarget | undefined) {
    const sample = snapshot(target);
    if (!sample || last?.position === sample.position) return;
    queued = sample;
    if (!sending) void deliver();
  }

  function onPlaying(event: Event) {
    activate(event.target ?? undefined);
  }

  function onCheckpoint(event: Event) {
    // A player may already be paused when the observer attaches. Seeking
    // while paused does not emit playing, so bind on the first seek as well.
    if (!current && event.target && (event.type === "seeked" || event.type === "pause")) {
      activate(event.target, true);
      return;
    }
    capture(event.target ?? undefined);
  }

  function attachPlayers() {
    for (const doc of playerDocuments(document)) {
      doc.addEventListener("load", onFrameLoad, options);
      doc.addEventListener("playing", onPlaying, options);
      for (const type of ["pause", "seeked", "ended"]) {
        doc.addEventListener(type, onCheckpoint, options);
      }
    }
  }

  function probePlayer(message: { kind?: string; origin?: string }, sender: { id?: string }, reply: (origin: string | null) => void) {
    if (sender.id === world.chrome.runtime.id && message?.kind === "episode-resume-target" && window === window.top) {
      reply(String(pendingResume()));
      return;
    }
    if (sender.id === world.chrome.runtime.id && message?.kind === "episode-resumed" && window === window.top) {
      clearResume();
      reply(null);
      return;
    }
    if (sender.id === world.chrome.runtime.id && message?.kind === "episode-page-label" && window === window.top) {
      reply(episodeLabel());
      return;
    }
    if (sender.id !== world.chrome.runtime.id || message?.kind !== "episode-player-probe" ||
        message.origin !== location.origin) return;
    reply(dominantFrame()?.origin ?? null);
  }

  function dominantFrame() {
    const frames = playerDocuments(document).flatMap(doc => [...doc.querySelectorAll("iframe")])
      .filter(frame => frame.src && !frame.contentDocument &&
        frame.ownerDocument.defaultView?.getComputedStyle(frame).visibility === "visible")
      .map(frame => ({ frame, box: frame.getBoundingClientRect() }))
      .filter(({ box }) => box.width >= 240 && box.height >= 135)
      .map(({ frame, box }) => ({ frame, origin: URL.canParse(frame.src) ? new URL(frame.src).origin : null, area: box.width * box.height }))
      .sort((a, b) => b.area - a.area);
    const [largest, next] = frames;
    return largest && (!next || largest.area >= next.area * 1.5) ? largest : null;
  }

  let previousFrame: HTMLIFrameElement | undefined;
  let previousSource: string | undefined;
  function discoverFrame() {
    const frame = dominantFrame()?.frame;
    if (frame === previousFrame && frame?.src === previousSource) return;
    previousFrame = frame;
    previousSource = frame?.src;
    if (frame) void world.chrome.runtime.sendMessage({ kind: "episode-frame-loaded", ancestors }).catch(() => {});
  }

  function onFrameLoad(event: Event) {
    if ((event.target as Element | null)?.localName !== "iframe") return;
    if (event.target === previousFrame) previousFrame = undefined;
    discoverFrame();
  }

  async function observe() {
    if (!episodeDocument) {
      const context = await world.chrome.runtime.sendMessage({ kind: "episode-site-context", ancestors });
      if (!context || typeof context !== "object" || !context.label) {
        world.mediaMarkEpisodeObserver = false;
        return;
      }
      embeddedLabel = context.label;
      resumeMs = context.resumeMs ?? 0;
    }
    world.chrome.runtime.onMessage.addListener(probePlayer);
    lifetime.signal.addEventListener("abort", () => world.chrome.runtime.onMessage.removeListener(probePlayer), { once: true });
    attachPlayers();
    discoverFrame();
    const discovery = window.setInterval(() => {
      attachPlayers();
      discoverFrame();
      if (!current?.video.isConnected) activate(undefined);
    }, 1000);
    const checkpoints = window.setInterval(() => {
      if (current && !sending && !current.video.ended) capture(undefined);
    }, 5000);
    lifetime.signal.addEventListener("abort", () => {
      window.clearInterval(discovery);
      window.clearInterval(checkpoints);
    }, { once: true });
    document.addEventListener("load", attachPlayers, options);
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) capture(undefined);
    }, options);
    window.addEventListener("pagehide", () => capture(undefined), options);
    activate(undefined);
  }
  void observe().catch(() => {});
})();
