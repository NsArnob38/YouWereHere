import { isTauri, invoke } from "@tauri-apps/api/core";
import { useEffect, useEffectEvent, useRef, useState, type ComponentProps, type CSSProperties, type KeyboardEvent } from "react";
import { Icon } from "./Icon";
import { LocalPlayer } from "./LocalPlayer";
import { formatPosition } from "./Dashboard";
import { closeLocal, episodeNeighbors, localInVlc, PlayerPublisher, startLocal, type LocalItem, type Neighbors, type PlayerSample } from "./localMedia";
import { registerPlayerHandoff } from "./playbackHandoff";

type Props = ComponentProps<typeof LocalPlayer>;
type Snapshot = {
  position_ms: number; duration_ms: number; state: number; rate: number; seekable: boolean;
  displayed_frames: number; played_audio_buffers: number;
  subtitle_track: number; subtitle_tracks: { id: number; name: string }[];
};
type NativeAction =
  | { kind: "open"; asset: string }
  | { kind: "bounds"; x: number; y: number; width: number; height: number; clip_top: number; clip_bottom: number;
      cutout: { left: number; top: number; right: number; bottom: number; corner_radius: number } | null }
  | { kind: "seek"; position_ms: number }
  | { kind: "rate"; rate: number }
  | { kind: "volume"; volume: number }
  | { kind: "add_subtitle" }
  | { kind: "select_subtitle"; track: number }
  | { kind: "fullscreen"; enabled: boolean }
  | { kind: "play" | "pause" | "snapshot" | "close" };

const PLAYING = 3;
const PAUSED = 4;
const ENDED = 6;
const FAILED = 7;
const DOCK_IDLE_MS = 2600;
const delay = () => new Promise<void>(resolve => setTimeout(resolve, 35));

function command(id: string, action: NativeAction) {
  return invoke<Snapshot | null>("native_player", { id, action });
}

export function LocalPlayerHost(props: Props) {
  const [native, setNative] = useState<boolean | null>(() => isTauri() ? null : false);
  useEffect(() => {
    if (!isTauri()) return;
    let mounted = true;
    void invoke<boolean>("native_player_available").then(value => {
      if (mounted) setNative(value === true);
    }, () => { if (mounted) setNative(false); });
    return () => { mounted = false; };
  }, []);
  if (native === null) return <p role="status">Checking local playback…</p>;
  return native ? <NativeLocalPlayer {...props} fallback={() => setNative(false)} /> : <LocalPlayer {...props} />;
}

type Lifetime = {
  id: string; active: boolean; opened: boolean; pending: Promise<void>;
  publisher: PlayerPublisher | null; orphan: string | null; verified: boolean;
};

function NativeLocalPlayer({ connection, item, done, onSelect, fallback }: Props & { fallback: () => void }) {
  const region = useRef<HTMLElement>(null), surface = useRef<HTMLDivElement>(null);
  const dock = useRef<HTMLDivElement>(null), playButton = useRef<HTMLButtonElement>(null);
  const lastInteraction = useRef(0), dockHovered = useRef(false);
  const owner = useRef<Lifetime | null>(null);
  const busyRef = useRef(false), writingFailed = useRef(false), polled = useRef(false);
  const [busy, setBusy] = useState(false), [opened, setOpened] = useState(false);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [dockVisible, setDockVisible] = useState(true);
  const [volume, setVolume] = useState(100), [draft, setDraft] = useState<number | null>(null);
  const [neighbors, setNeighbors] = useState<Neighbors>({ previous: null, next: null });
  const [message, setMessage] = useState("Opening the original file…");
  const playing = snapshot?.state === PLAYING;
  const showDock = !fullscreen || dockVisible || !playing || busy;
  const revealDock = () => {
    lastInteraction.current = performance.now();
    setDockVisible(true);
  };

  useEffect(() => {
    const life = owner.current;
    if (!fullscreen || !opened || !life) return;
    revealDock();
    let pending = false, active = true;
    const poll = window.setInterval(async () => {
      if (pending || !life.active || document.hidden) return;
      pending = true;
      try {
        const moved = await invoke<boolean>("native_pointer_activity", { id: life.id });
        if (!active || !life.active) return;
        const focused = dock.current?.contains(document.activeElement) &&
          document.activeElement?.matches(":focus-visible");
        if (moved === true || dockHovered.current || focused || !playing || busyRef.current) {
          revealDock();
        } else if (performance.now() - lastInteraction.current >= DOCK_IDLE_MS) {
          if (dock.current?.contains(document.activeElement)) region.current?.focus({ preventScroll: true });
          setDockVisible(false);
        }
      } catch {
        // DOM input remains a usable way to reveal controls during IPC recovery.
      } finally { pending = false; }
    }, 125);
    return () => { active = false; window.clearInterval(poll); };
  }, [fullscreen, opened, playing]);

  const save = (life: Lifetime, value: Snapshot, kind: PlayerSample["kind"]) => {
    if (!life.verified || value.position_ms < 0 || value.duration_ms <= 0) return;
    life.publisher?.capture({
      currentTime: value.position_ms / 1000, duration: value.duration_ms / 1000,
      paused: value.state !== PLAYING, playbackRate: value.rate,
    }, kind);
  };

  useEffect(() => {
    region.current?.focus();
    const life: Lifetime = { id: crypto.randomUUID(), active: true, opened: false,
      pending: Promise.resolve(), publisher: null, orphan: null, verified: false };
    owner.current = life;
    setOpened(false);
    setFullscreen(false);
    setSnapshot(null);
    life.pending = Promise.resolve().then(async () => {
      if (!life.active) return;
      await command(life.id, { kind: "open", asset: item.id });
      life.opened = true;
      if (life.active) { setOpened(true); setMessage("Ready. Press Play to resume."); }
    }).catch(() => {
      if (life.active) setMessage("Native playback could not open this file. Try the compatibility player or VLC.");
    });
    const abort = new AbortController();
    if (item.kind === "episode") {
      void episodeNeighbors(connection, item.id, abort.signal).then(value => {
        if (life.active) setNeighbors(value);
      }).catch(() => {});
    }
    const heartbeat = window.setInterval(async () => {
      if (!life.active || !life.verified || busyRef.current || polled.current) return;
      polled.current = true;
      try {
        const value = await command(life.id, { kind: "snapshot" });
        if (!value || !life.active || busyRef.current) return;
        setSnapshot(value);
        if (value.state === PLAYING && !writingFailed.current) save(life, value, "heartbeat");
        if (value.state === FAILED) setMessage("Native playback stopped with an error.");
      } catch {
        if (life.active) setMessage("The native player stopped responding.");
      } finally { polled.current = false; }
    }, 750);
    return () => {
      life.active = false;
      abort.abort();
      window.clearInterval(heartbeat);
      void life.pending.then(async () => {
        if (life.opened) await command(life.id, { kind: "close" });
        if (life.orphan) await closeLocal(connection, life.orphan);
        await life.publisher?.close();
      }).catch(() => {});
    };
  }, [connection, item.id, item.kind]);

  useEffect(() => {
    const life = owner.current, element = surface.current;
    if (!opened || !life || !element) return;
    let frame = 0, pending = false, dirty = false, last = "";
    const layout = () => {
      if (frame || !life.active) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (pending) { dirty = true; return; }
        const rect = element.getBoundingClientRect(), scale = window.devicePixelRatio;
        const px = (value: number) => Math.round(value * scale);
        const height = Math.max(0, px(rect.height));
        const width = Math.max(0, px(rect.width));
        const clipTop = Math.max(0, Math.min(height, px(-rect.top)));
        const clipBottom = document.hidden ? clipTop :
          Math.max(clipTop, Math.min(height, px(window.innerHeight - rect.top)));
        const dockElement = fullscreen && showDock ? dock.current : null;
        const within = (value: number, max: number) => Math.max(0, Math.min(max, value));
        let cutout: Extract<NativeAction, { kind: "bounds" }>["cutout"] = null;
        if (dockElement) {
          const box = dockElement.getBoundingClientRect();
          const left = within(Math.floor((box.left - rect.left) * scale), width);
          const top = within(Math.floor((box.top - rect.top) * scale), height);
          const right = within(Math.ceil((box.right - rect.left) * scale), width);
          const bottom = within(Math.ceil((box.bottom - rect.top) * scale), height);
          const radius = parseFloat(getComputedStyle(dockElement).borderTopLeftRadius) || 0;
          cutout = { left, top, right, bottom,
            corner_radius: within(px(radius), Math.floor(Math.min(right - left, bottom - top) / 2)) };
        }
        const next: NativeAction = { kind: "bounds", x: px(rect.left), y: px(rect.top),
          width, height, clip_top: clipTop, clip_bottom: clipBottom, cutout };
        const key = JSON.stringify(next);
        if (last === key) return;
        last = key;
        pending = true;
        void command(life.id, next).catch(() => {}).finally(() => {
          pending = false;
          if (dirty) { dirty = false; layout(); }
        });
      });
    };
    const observer = new ResizeObserver(layout);
    observer.observe(element);
    if (dock.current) observer.observe(dock.current);
    window.addEventListener("scroll", layout, true);
    window.addEventListener("resize", layout);
    document.addEventListener("visibilitychange", layout);
    layout();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("scroll", layout, true);
      window.removeEventListener("resize", layout);
      document.removeEventListener("visibilitychange", layout);
    };
  }, [opened, fullscreen, showDock]);

  const waitFor = async (life: Lifetime, accepts: (value: Snapshot) => boolean) => {
    const deadline = performance.now() + 6000;
    while (life.active && performance.now() < deadline) {
      const value = await command(life.id, { kind: "snapshot" });
      if (value?.state === FAILED) break;
      if (value && accepts(value)) return value;
      await delay();
    }
    throw new Error("Native playback did not settle");
  };

  const operation = (fn: (life: Lifetime) => Promise<void>, failure: string) => {
    const life = owner.current;
    if (!life || busyRef.current) return Promise.resolve(false);
    busyRef.current = true;
    setBusy(true);
    const executed = life.pending.then(async () => {
      if (!life.active) return false;
      await fn(life);
      return true;
    }).catch(() => {
      if (life.active) setMessage(failure);
      return false;
    }).finally(() => {
      busyRef.current = false;
      if (life.active) setBusy(false);
    });
    life.pending = executed.then(() => {});
    return executed;
  };

  const seek = async (life: Lifetime, target: number) => {
    const before = await command(life.id, { kind: "snapshot" });
    await command(life.id, { kind: "seek", position_ms: Math.round(target) });
    await delay();
    const value = await waitFor(life, state =>
      (state.state === PAUSED || state.state === PLAYING &&
        state.displayed_frames !== (before?.displayed_frames ?? 0)) &&
      Math.abs(state.position_ms - target) <= 1200);
    setSnapshot(value);
    return value;
  };

  const playPause = () => operation(async life => {
    const state = await command(life.id, { kind: "snapshot" });
    if (state?.state === PLAYING) {
      await command(life.id, { kind: "pause" });
      const value = await waitFor(life, sample => sample.state === PAUSED);
      save(life, value, "pause");
      await life.publisher?.flush();
      setSnapshot(value);
      setMessage("Paused. Progress saved locally.");
      return;
    }

    await life.publisher?.close();
    life.publisher = null;
    const session = await startLocal(connection, item.id);
    life.orphan = session.session_id;
    if (!life.active) return;
    life.verified = false;
    try {
      await command(life.id, { kind: "play" });
      let value = await waitFor(life, sample => sample.state === PLAYING && sample.duration_ms > 0 && sample.position_ms >= 0 && sample.seekable);
      if (!life.active) return;
      if (session.position_ms > value.duration_ms) throw new Error("Bookmark outside playable range");
      if (session.position_ms === value.duration_ms) {
        await command(life.id, { kind: "pause" });
        await waitFor(life, sample => sample.state === PAUSED);
        await seek(life, Math.max(0, value.duration_ms - 250));
        await closeLocal(connection, session.session_id);
        life.orphan = null;
        setMessage("At the saved end position. Seek back to continue.");
        return;
      }
      if (Math.abs(value.position_ms - session.position_ms) > 1200 || session.position_ms > 0 && state?.state !== PAUSED) {
        value = await seek(life, session.position_ms);
      }
      if (!life.active) return;
      writingFailed.current = false;
      life.publisher = new PlayerPublisher(connection, session.session_id, () => {
        writingFailed.current = true;
        if (life.active) {
          void command(life.id, { kind: "pause" }).catch(() => {});
          setMessage("Progress could not be saved. Use Retry saving.");
        }
      });
      life.orphan = null;
      life.verified = true;
      save(life, value, "play");
      setSnapshot(value);
      setMessage("Playing the original file.");
    } catch (error) {
      if (life.active) await command(life.id, { kind: "pause" }).catch(() => {});
      if (life.orphan) { await closeLocal(connection, life.orphan); life.orphan = null; }
      throw error;
    }
  }, "Playback could not start or restore its position. Your saved bookmark was kept.");

  const finish = (target?: LocalItem, external = false, useFallback = false) => operation(async life => {
    if (life.opened) {
      const current = await command(life.id, { kind: "snapshot" });
      if (current?.state === PLAYING) {
        await command(life.id, { kind: "pause" });
        const value = await waitFor(life, state => state.state === PAUSED);
        save(life, value, "pause");
      }
    }
    if (life.orphan) { await closeLocal(connection, life.orphan); life.orphan = null; }
    await life.publisher?.close();
    life.publisher = null;
    if (life.opened) {
      await command(life.id, { kind: "close" });
      life.opened = false;
      setOpened(false);
      setFullscreen(false);
    }
    if (external) await localInVlc(connection, item.id);
    if (useFallback) fallback();
    else if (target && onSelect) onSelect(target);
    else done();
  }, "Progress or player handoff could not be confirmed.");

  const handoff = useRef(finish);
  handoff.current = finish;
  useEffect(() => registerPlayerHandoff(async () => {
    if (!await handoff.current()) throw new Error("Progress handoff unconfirmed");
  }), []);

  const jump = (target: number, relative = false) => {
    setDraft(null);
    if (!snapshot?.seekable) return;
    void operation(async life => {
      try {
        const current = relative ? await command(life.id, { kind: "snapshot" }) : null;
        const destination = target + (relative ? current?.position_ms ?? snapshot.position_ms : 0);
        const value = await seek(life, Math.max(0, Math.min(snapshot.duration_ms - 1, destination)));
        if (!life.verified && !life.publisher && !life.orphan && value.state === PAUSED) {
          const started = await startLocal(connection, item.id);
          life.orphan = started.session_id;
          if (!life.active) return;
          life.publisher = new PlayerPublisher(connection, started.session_id, () => {
            writingFailed.current = true;
            if (life.active) setMessage("Progress could not be saved. Use Retry saving.");
          });
          life.verified = true;
          life.orphan = null;
        }
        if (life.publisher) life.verified = true;
        save(life, value, "seek");
      } catch (error) {
        life.verified = false;
        if (life.active) await command(life.id, { kind: "pause" }).catch(() => {});
        throw error;
      }
    }, "The native seek did not settle. Your saved position is kept.");
  };
  const changeFullscreen = (enabled: boolean) => operation(async life => {
    if (!life.opened) return;
    await command(life.id, { kind: "fullscreen", enabled });
    if (life.active) {
      dockHovered.current = false;
      revealDock();
      setFullscreen(enabled);
      region.current?.focus({ preventScroll: true });
    }
  }, "The native player could not change fullscreen mode.");

  const handleFullscreenKeyOutsidePlayer = useEffectEvent((event: globalThis.KeyboardEvent) => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey ||
        (event.target instanceof Node && region.current?.contains(event.target))) return;
    if (event.key === "Escape") {
      event.preventDefault();
      void changeFullscreen(false);
    } else if (event.key === "Tab" && opened) {
      event.preventDefault();
      revealDock();
      region.current?.focus({ preventScroll: true });
    }
  });
  useEffect(() => {
    if (!fullscreen) return;
    const listener = (event: globalThis.KeyboardEvent) => handleFullscreenKeyOutsidePlayer(event);
    document.addEventListener("keydown", listener);
    return () => document.removeEventListener("keydown", listener);
  }, [fullscreen]);

  const keys = (event: KeyboardEvent<HTMLElement>) => {
    if (fullscreen) {
      revealDock();
      if (event.key === "Tab" && !showDock) {
        event.preventDefault();
        requestAnimationFrame(() => playButton.current?.focus());
        return;
      }
    }
    if (event.key === "Escape" && fullscreen && !event.defaultPrevented) {
      event.preventDefault();
      void changeFullscreen(false);
      return;
    }
    if (event.target !== event.currentTarget || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || busy || !opened) return;
    if (event.key === " " || event.key.toLowerCase() === "k") void playPause();
    else if (event.key.toLowerCase() === "f") void changeFullscreen(!fullscreen);
    else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      jump(event.key === "ArrowLeft" ? -10_000 : 10_000, true);
    } else return;
    event.preventDefault();
  };
  const subtitleTracks = snapshot?.subtitle_tracks ?? [];
  const selectedSubtitle = snapshot?.subtitle_track ?? -1;
  const subtitleTrack = subtitleTracks.some(track => track.id === selectedSubtitle) ? selectedSubtitle : -1;
  const position = Math.max(0, snapshot?.position_ms ?? item.position_ms);
  const duration = Math.max(0, snapshot?.duration_ms ?? 0);
  const progress = duration > 0 ? (draft ?? position) / duration * 100 : 0;
  return <section ref={region} className="local-player" tabIndex={0} aria-label={`Player: ${item.title}`} onKeyDown={keys}>
    <header className="player-header">
      <span className="player-mark"><Icon name="play" /></span>
      <div className="player-heading"><h2>{item.title}</h2></div>
      <button className="player-close" disabled={busy} onClick={() => void finish()}><Icon name="check" />Save &amp; close player</button>
    </header>
    <div className={fullscreen ? "player-stage native-fullscreen" : "player-stage"} onPointerMove={fullscreen ? revealDock : undefined}>
      <div className="native-video-surface" ref={surface} aria-label="Native video surface" />
      <div ref={dock} className="player-tools native-player-tools playback-dock" data-visible={showDock}
        inert={!showDock} onPointerEnter={() => { dockHovered.current = true; revealDock(); }}
        onPointerLeave={() => { dockHovered.current = false; revealDock(); }}>
        {fullscreen && <div className="dock-heading"><Icon name="film" /><span>{item.title}</span></div>}
        <label className="native-timeline">
          <span>{formatPosition(draft ?? position)}</span>
          <input aria-label="Playback position" type="range" min={0} max={Math.max(1, duration - 1)} step={100}
            style={{ "--played": String(Math.max(0, Math.min(100, progress))) + "%" } as CSSProperties}
            value={Math.min(Math.max(0, duration - 1), draft ?? position)}
            disabled={busy || !snapshot?.seekable} onChange={event => setDraft(event.currentTarget.valueAsNumber)}
            onPointerUp={event => jump(event.currentTarget.valueAsNumber)}
            onKeyUp={event => { if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"].includes(event.key)) jump(event.currentTarget.valueAsNumber); }}
            onBlur={() => { if (draft !== null) jump(draft); }} />
          <span>{duration > 0 ? formatPosition(duration) : "—"}</span>
        </label>
        <div className="player-tool-row">
          <div className="player-tool-group">
            <button className="dock-icon" disabled={busy || !snapshot?.seekable} title="Back 10 seconds" aria-label="Back 10 seconds" onClick={() => jump(-10000, true)}><Icon name="skip-back" /></button>
            <button ref={playButton} className="dock-icon dock-play" disabled={busy || !opened || snapshot?.state === ENDED} title={playing ? "Pause" : "Play"} aria-label={playing ? "Pause" : "Play"} onClick={() => void playPause()}><Icon name={playing ? "pause" : "play"} /></button>
            <button className="dock-icon" disabled={busy || !snapshot?.seekable} title="Forward 10 seconds" aria-label="Forward 10 seconds" onClick={() => jump(10000, true)}><Icon name="skip-forward" /></button>
          </div>
          <div className="player-tool-group dock-secondary">
            <button className="dock-icon" title="Add subtitles (.srt or .vtt)" aria-label="Add subtitles"
              disabled={busy || !opened} onClick={() => void operation(async life => {
                const value = await command(life.id, { kind: "add_subtitle" });
                if (!value || !life.active) return;
                setSnapshot(current => current ? value : current);
                setMessage(value.state === PLAYING || value.state === PAUSED
                  ? "Subtitle file added." : "Subtitle file added. Press Play to see it.");
              }, "Could not add subtitles. Choose a local UTF-8 SRT or VTT file under 1 MiB.")}>
              <Icon name="captions" />
            </button>
            {subtitleTracks.length > 0 && <label className="dock-setting dock-subtitle-track">
              <select aria-label="Subtitle track" value={subtitleTrack} disabled={busy}
                onChange={event => {
                  const track = Number(event.currentTarget.value);
                  void operation(async life => {
                    const value = await command(life.id, { kind: "select_subtitle", track });
                    if (life.active && value) setSnapshot(value);
                  }, "Could not switch subtitle tracks.");
                }}>
                <option value={-1}>Subtitles off</option>
                {subtitleTracks.map(track => <option key={track.id} value={track.id}>{track.name}</option>)}
              </select>
            </label>}
            <label className="dock-setting"><Icon name="speed" /><select aria-label="Playback speed" disabled={busy || !snapshot} value={snapshot?.rate ?? 1}
              onChange={event => {
                const rate = Number(event.target.value);
                void operation(async life => setSnapshot(await command(life.id, { kind: "rate", rate })), "This playback speed is unavailable.");
              }}>{[.5, .75, 1, 1.25, 1.5, 2].map(rate => <option key={rate} value={rate}>{rate}×</option>)}</select></label>
            <label className="dock-setting"><Icon name="volume" /><input aria-label="Volume" type="range" min={0} max={100} value={volume} disabled={!snapshot || busy} onChange={event => {
              const value = event.currentTarget.valueAsNumber, life = owner.current;
              if (!life?.opened) return;
              setVolume(value);
              void command(life.id, { kind: "volume", volume: value }).catch(() => {
                if (life.active) setMessage("The native volume control is unavailable.");
              });
            }} /></label>
            <button className="dock-icon" disabled={!opened || busy} aria-pressed={fullscreen} onClick={() => void changeFullscreen(!fullscreen)}
              title={fullscreen ? "Exit fullscreen" : "Fullscreen"} aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen"}>
              <Icon name={fullscreen ? "collapse" : "expand"} />
            </button>
          </div>
        </div>
        {!fullscreen && <p className="native-engine-label">Native playback · Original video</p>}
        {fullscreen && <p className="sr-only" role="status">{message}</p>}
      </div>
    </div>
    {item.kind === "episode" && <nav className="episode-navigation" aria-label="Episode navigation">
      <button disabled={busy || !neighbors.previous || !onSelect} onClick={() => neighbors.previous && void finish(neighbors.previous)}>
        <Icon name="arrow" className="episode-back" /> <span>Previous episode{neighbors.previous && <strong>{neighbors.previous.title}</strong>}</span>
      </button>
      <button disabled={busy || !neighbors.next || !onSelect} onClick={() => neighbors.next && void finish(neighbors.next)}>
        <span>Next episode{neighbors.next && <strong>{neighbors.next.title}</strong>}</span> <Icon name="arrow" />
      </button>
    </nav>}
    <footer className="player-footer">
      {!fullscreen && <p role="status" className="player-status"><span>{message}</span></p>}
      <div className="player-actions">
        <button disabled={busy} onClick={() => void finish(undefined, true)}>Save &amp; continue in VLC</button>
        <button disabled={busy} onClick={() => void finish(undefined, false, true)}>Use compatibility player</button>
        <button disabled={busy} onClick={() => void operation(async life => {
          if (!life.publisher || !life.verified) { setMessage("There is no verified playback to save yet."); return; }
          await life.publisher.flush();
          writingFailed.current = false;
          setMessage("Pending progress saved.");
        }, "Progress could not be saved. Try again.")}>Retry saving</button>
      </div>
    </footer>
  </section>;
}
