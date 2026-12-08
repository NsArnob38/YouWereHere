(() => {
  const world = globalThis as typeof globalThis & {
    mediaMarkYouTubeProbe?: (active: boolean, lease?: string) => boolean;
    chrome: { runtime: { id?: string; sendMessage(value: YouTubeObservation): Promise<boolean | "reset"> } };
  };
  if (world.mediaMarkYouTubeProbe || window !== window.top) return;

  const events = ["loadedmetadata", "playing", "pause", "seeked", "waiting", "stalled", "ended", "emptied"] as const;
  let observer: AbortController | null = null;
  type Selection = { id: string; element: HTMLVideoElement; mediaSource: string };
  let current: Selection | null = null;
  let previous: Selection | null = null;
  let lastAd: Selection | null = null;
  let epoch = 0;
  let lease = "";
  let failed = false;
  let activation = 0;
  let pending = 0;
  let delivery = Promise.resolve();
  let session: { id: string; start: number; sequence: number; video: string } | null = null;
  let discarded = "";
  let lastPosition: number | null = null;
  let lastPeriodicSample = 0;

  function retireObserver() {
    activation += 1;
    observer?.abort();
    observer = null;
    session = current = previous = lastAd = null;
    lease = "";
  }

  function runtimeAvailable() {
    try {
      return Boolean(world.chrome.runtime?.id);
    } catch {
      return false;
    }
  }

  async function sendObservation(message: YouTubeObservation) {
    try {
      if (runtimeAvailable()) return await world.chrome.runtime.sendMessage(message);
      retireObserver();
    } catch (error) {
      // Chrome can throw before sendMessage returns a Promise to the content script.
      if (!runtimeAvailable() || (error instanceof Error && error.message.includes("Extension context invalidated"))) {
        retireObserver();
      }
    }
    return false;
  }

  function observedTitle(videoId: string) {
    const watch = document.querySelector("ytd-watch-flexy[video-id]");
    if (watch?.getAttribute("video-id") !== videoId) return undefined;
    const heading = watch.querySelector("ytd-watch-metadata h1")?.textContent?.trim();
    const tabTitle = document.title.replace(/^\(\d+\)\s+/, "").replace(/\s+-\s+YouTube$/, "").trim();
    return heading && heading === tabTitle ? heading : undefined;
  }

  function queue(message: YouTubeObservation) {
    if (failed || pending >= 24) { failed = true; return; }
    const owner = activation;
    pending += 1;
    delivery = delivery.then(async () => {
      if (activation !== owner || failed || discarded === message.session) return;
      const saved = await sendObservation(message);
      if (activation !== owner) return;
      if (message.lease === "native" && saved !== true) {
        discarded = message.session;
        if (session?.id !== message.session) return;
        session = null;
        if (saved === "reset" && message.event !== "disconnect") {
          const restarted = { ...message, event: "snapshot" as const, sequence: 0,
            session: crypto.randomUUID(), eventId: crypto.randomUUID(), elapsed: 0 };
          session = { id: restarted.session, start: performance.now(), sequence: 1, video: message.video };
          const accepted = await sendObservation(restarted);
          if (activation === owner && accepted !== true && session?.id === restarted.session) {
            discarded = restarted.session;
            session = null;
          }
        }
        return;
      }
      if (!saved && activation === owner) {
        failed = true;
        console.info("[MediaMark YouTube tracking] Local service did not acknowledge playback. Check pairing.");
      }
    }).finally(() => { pending -= 1; });
  }

  function publish(event: YouTubeObservation["event"], item: Selection | null) {
    if (!lease || failed) return;
    const video = item?.element;
    if (item && (!video?.readyState || !Number.isFinite(video.currentTime))) return;
    if (!item && event !== "disconnect") return;
    if (!session) {
      if (!item || event === "disconnect") return;
      session = { id: crypto.randomUUID(), start: performance.now(), sequence: 0, video: item.id };
    }
    const duration = video && Number.isFinite(video.duration) && video.duration > 0
      ? Math.max(1, Math.round(video.duration * 1000)) : null;
    const position = video ? Math.max(0, Math.round(video.currentTime * 1000)) : null;
    lastPosition = position;
    const sequence = session.sequence++;
    queue({
      kind: "youtube-observation",
      event: sequence === 0 ? "snapshot" : event,
      eventId: crypto.randomUUID(), session: session.id, video: session.video, sequence, lease,
      title: item ? observedTitle(item.id) : undefined,
      elapsed: sequence === 0 ? 0 : Math.round(performance.now() - session.start),
      occurred: new Date().toISOString(),
      duration, position: position !== null && duration !== null ? Math.min(position, duration) : position,
      rate: video && video.playbackRate > 0 && video.playbackRate <= 16 ? video.playbackRate : 1,
      state: event === "disconnect" ? "disconnected" :
        event === "play" ? "playing" : event === "pause" || video?.paused ? "paused" : "playing",
    });
  }

  function closeEpoch(finalSample: Selection | null = null) {
    if (current) summary("epoch_closed", null);
    if (session) publish("disconnect", finalSample);
    session = null;
    current = null;
    lastPosition = null;
  }

  function selection() {
    const page = new URL(location.href);
    const ids = page.searchParams.getAll("v");
    const root = document.querySelector("ytd-watch-flexy[video-id]");
    if (page.origin !== "https://www.youtube.com" || page.pathname !== "/watch" ||
        ids.length !== 1 || !/^[\w-]{11}$/.test(ids[0])) return null;
    const player = root?.querySelector("#movie_player");
    if (!player) return null;
    const videos = player.querySelectorAll<HTMLVideoElement>("video.html5-main-video");
    if (videos.length !== 1) return null;
    return {
      id: ids[0],
      element: videos[0],
      mediaSource: videos[0].currentSrc,
      matchesWatch: root?.getAttribute("video-id") === ids[0],
      isAd: player.matches(".ad-showing, .ad-interrupting"),
    };
  }

  function summary(event: string, video: HTMLVideoElement | null) {
    console.info("[MediaMark YouTube probe] " + JSON.stringify({
      event, epoch,
      hasIdentity: video !== null,
      hasPosition: video !== null && video.readyState > 0 && Number.isFinite(video.currentTime),
      hasDuration: video !== null && Number.isFinite(video.duration) && video.duration > 0,
    }));
  }

  function refresh(metadataTarget?: EventTarget | null) {
    const observed = selection();
    if (observed?.isAd && (observed.mediaSource || lastAd?.element !== observed.element)) {
      lastAd = observed;
    }
    const adSourceStillLoaded = observed && lastAd?.element === observed.element &&
      (!observed.mediaSource || observed.mediaSource === lastAd.mediaSource || observed.element.readyState === 0);
    const next = observed?.matchesWatch && !observed.isAd && !adSourceStillLoaded ? observed : null;
    if (next) lastAd = null;
    // On same-tab navigation Chrome may load the new source before YouTube
    // updates its watch container. Never resume from the old source alone.
    if (next && previous && next.element === previous.element && next.id !== previous.id &&
        metadataTarget !== next.element &&
        !(next.mediaSource && next.mediaSource !== previous.mediaSource && next.element.readyState > 0)) {
      closeEpoch();
      return;
    }
    if (next?.id === current?.id && next?.element === current?.element) {
      if (next?.mediaSource) previous = next;
      return;
    }
    closeEpoch();
    current = next;
    if (next) {
      previous = next;
      epoch += 1;
      summary("epoch_started", next.element);
    }
  }

  world.mediaMarkYouTubeProbe = (enabled, useLease = "") => {
    if (!enabled) {
      observer?.abort();
      observer = null;
      closeEpoch();
      lease = "";
      previous = null;
      lastAd = null;
      return false;
    }
    if (location.origin !== "https://www.youtube.com" ||
        (useLease !== "native" && location.pathname !== "/watch")) return false;
    if (observer && lease === useLease && !failed) return true;
    if (observer) world.mediaMarkYouTubeProbe?.(false);

    activation += 1;
    lease = useLease;
    failed = false;
    observer = new AbortController();
    const { signal } = observer;
    for (const type of events) {
      document.addEventListener(type, event => {
        refresh(type === "loadedmetadata" ? event.target : null);
        if (type !== "loadedmetadata" && current && event.target === current.element) {
          summary(event.type, current.element);
          if (type === "playing") publish("play", current);
          if (type === "pause") publish("pause", current);
          if (type === "seeked") publish("seek", current);
        }
      }, { capture: true, signal });
    }
    document.addEventListener("yt-navigate-finish", () => refresh(), { signal });
    window.addEventListener("pagehide", () => {
      const observed = selection();
      const finalSample = lease === "native" && observed?.matchesWatch && !observed.isAd &&
        observed.id === current?.id && observed.element === current.element &&
        observed.mediaSource === current.mediaSource && observed.element.readyState > 0 &&
        !observed.element.seeking && Number.isFinite(observed.element.currentTime) ? observed : null;
      closeEpoch(finalSample);
    }, { signal });
    const timer = window.setInterval(() => {
      if (lease && !runtimeAvailable()) {
        retireObserver();
        return;
      }
      refresh();
      const video = current?.element;
      if (lease === "native" && video && !video.paused && !video.seeking && video.readyState >= 3 &&
          Number.isFinite(video.currentTime) && Math.round(video.currentTime * 1000) !== lastPosition &&
          performance.now() - lastPeriodicSample >= 5000) {
        lastPeriodicSample = performance.now();
        publish("heartbeat", current);
      }
    }, 250);
    signal.addEventListener("abort", () => window.clearInterval(timer), { once: true });
    refresh();
    return true;
  };
})();
