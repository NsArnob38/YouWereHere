import { useEffect, useRef, useState } from "react";
import type { ApiConnection } from "./api";
import { closeLocal, episodeNeighbors, localInVlc, mediaUrl, prepareLocal, PlayerPublisher, startLocal, type LocalItem, type Neighbors } from "./localMedia";
import { Icon } from "./Icon";
import { registerPlayerHandoff } from "./playbackHandoff";
import { PlayerAudio } from "./PlayerAudio";
import { PlayerTools } from "./PlayerTools";
import { openLocalStream, type LocalStream } from "./localStream";

type PlayerLifetime = {
  active: boolean; cancelled: boolean; preparation: AbortController; setup: Promise<void>; orphan: string | null; stream: LocalStream | null;
};

export function LocalPlayer({ connection, item, done, onSelect }: { connection: ApiConnection; item: LocalItem; done: () => void; onSelect?: (item: LocalItem) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const region = useRef<HTMLElement>(null);
  useEffect(() => { region.current?.focus(); }, [item.id]);
  const publisher = useRef<PlayerPublisher | null>(null);
  const [url, setUrl] = useState("");
  const [message, setMessage] = useState("Preparing local playback…");
  const [busy, setBusy] = useState(false);
  const [activating, setActivating] = useState(false);
  const [converted, setConverted] = useState(false);
  const [neighbors, setNeighbors] = useState<Neighbors>({ previous: null, next: null });
  const [navigationError, setNavigationError] = useState(false);
  const ready = useRef(false), initializing = useRef(false), resuming = useRef(false);
  const restored = useRef(false), finishing = useRef(false);
  const lifetime = useRef<PlayerLifetime | null>(null);
  const initialPosition = useRef(0);
  const saveBeforeVlc = useRef<() => Promise<void>>(async () => {});
  useEffect(() => registerPlayerHandoff(() => saveBeforeVlc.current()), []);
  useEffect(() => {
    let active = true; const controller = new AbortController(); const timeout = setTimeout(() => controller.abort(), 5000);
    void episodeNeighbors(connection, item.id, controller.signal).then(value => { if (active) setNeighbors(value); }).catch(() => { if (active) setNavigationError(true); }).finally(() => clearTimeout(timeout));
    return () => { active = false; controller.abort(); };
  }, [connection, item.id]);
  const fail = () => { ready.current = false; video.current?.pause(); setMessage("Playback or progress saving failed. Retry saving before closing, or use VLC for unsupported formats."); };
  useEffect(() => {
    const preparation = new AbortController();
    const owner: PlayerLifetime = { active: true, cancelled: false, preparation, setup: Promise.resolve(), orphan: null, stream: null };
    lifetime.current = owner;
    ready.current = false; restored.current = false; initializing.current = false;
    owner.setup = (async () => {
      // Let StrictMode cleanup cancel before starting any backend preparation.
      await Promise.resolve();
      if (!owner.active || owner.cancelled) return;
      owner.stream = await openLocalStream(connection, item.id);
      if (!owner.active || owner.cancelled) return;
      const compatible = owner.stream !== null || await prepareLocal(connection, item.id, preparation.signal, () => {
        if (owner.active && !owner.cancelled) setMessage("Preparing compatible audio locally. This may take a few minutes; the original file stays unchanged. Close MediaMark to cancel processing.");
      });
      if (!owner.active || owner.cancelled) return;
      setConverted(compatible);
      const source = owner.stream ? "" : await mediaUrl(item.id);
      // A cancelled preparation must not replace the active backend actor.
      // React StrictMode intentionally mounts/cleans up twice in development.
      if (!owner.active || owner.cancelled) return;
      const session = await startLocal(connection, item.id);
      owner.orphan = session.session_id;
      if (!owner.active || owner.cancelled) return;
      initialPosition.current = session.position_ms / 1000;
      publisher.current = new PlayerPublisher(connection, session.session_id, () => { if (owner.active) fail(); });
      owner.orphan = null;
      if (owner.stream && video.current) owner.stream.attach(video.current, initialPosition.current, () => { if (owner.active && !owner.cancelled) fail(); });
      setUrl(source); setMessage("Loading local playback…");
    })().catch(() => { if (owner.active && !owner.cancelled) { ready.current = false; setMessage("Could not prepare this file for in-app playback. Check free disk space and your VLC installation, or use Save & continue in VLC. Your bookmark is preserved."); } });
    const timer = window.setInterval(() => { if (ready.current && !resuming.current && video.current && !video.current.seeking && !video.current.paused) publisher.current?.capture(video.current, "heartbeat"); }, 1000);
    return () => {
      owner.active = false; owner.cancelled = true; preparation.abort(); window.clearInterval(timer);
      ready.current = false; video.current?.pause();
      const current = publisher.current; publisher.current = null;
      void owner.setup.then(async () => {
        await owner.stream?.close();
        if (owner.orphan) { await closeLocal(connection, owner.orphan); owner.orphan = null; }
        await current?.close();
      }).catch(() => {});
    };
  }, [connection, item.id]);
  const metadata = () => {
    const element = video.current!;
    if (finishing.current || !publisher.current) return;
    restored.current = false;
    if (!Number.isFinite(element.duration) || element.duration <= 0 || initialPosition.current > element.duration) {
      ready.current = false; element.pause();
      setMessage("The saved position could not be restored for this file. Your bookmark is preserved. Use VLC or check the file.");
      return;
    }
    initializing.current = true;
    if (initialPosition.current > 0) element.currentTime = initialPosition.current;
    else { initializing.current = false; restored.current = true; ready.current = true; publisher.current?.capture(element, "pause"); setMessage("Ready. Press play to continue from your saved position."); }
  };
  const seeked = () => {
    if (!video.current || video.current.error || finishing.current || resuming.current || (!ready.current && !initializing.current)) return;
    if (initializing.current && Math.abs(video.current.currentTime - initialPosition.current) > 2) { fail(); return; }
    const initialRestore = initializing.current;
    initializing.current = false; restored.current = true; ready.current = true;
    publisher.current?.capture(video.current, "seek");
    if (initialRestore) setMessage("Ready. Press play to continue from your saved position.");
  };
  const playing = async () => {
    const element = video.current;
    const owner = lifetime.current, current = publisher.current;
    // Buffer recovery may repeat playing while the same activation is pending.
    if (resuming.current) return;
    if (!element || !owner?.active || !current || finishing.current || initializing.current || !ready.current) { element?.pause(); return; }
    resuming.current = true;
    setActivating(true);
    // Each explicit activation gets a fresh epoch so switching from VLC selects it.
    try {
      await current.close();
      if (!owner.active || finishing.current) return;
      const session = await startLocal(connection, item.id);
      if (!owner.active) { await closeLocal(connection, session.session_id); return; }
      publisher.current = new PlayerPublisher(connection, session.session_id, () => { if (owner.active) fail(); });
      publisher.current.capture(element, "play");
      setMessage(element.paused ? "Paused. Progress is saved locally." : "Playing in MediaMark. Progress is saved locally and shared with VLC.");
    } catch { if (owner.active) fail(); } finally { resuming.current = false; if (owner.active) setActivating(false); }
  };
  const finish = async (vlc = false, target?: LocalItem) => {
    if (finishing.current) return false;
    if (resuming.current) { setMessage("Playback is starting. Wait a moment before switching players or episodes."); return false; }
    finishing.current = true;
    const owner = lifetime.current;
    if (owner) { owner.cancelled = true; owner.preparation.abort(); }
    const canSave = ready.current && !initializing.current && !video.current?.error;
    setBusy(true); ready.current = false;
    video.current?.pause();
    try {
      // A pending startup owns the backend until its result and exact cleanup settle.
      await owner?.setup;
      if (owner && !owner.active) return false;
      if (owner?.orphan) { await closeLocal(connection, owner.orphan); owner.orphan = null; }
      if (canSave && video.current && video.current.readyState >= 1) publisher.current?.capture(video.current, "pause");
      if (owner?.stream) { restored.current = false; await owner.stream.close(); }
      await publisher.current?.close(); publisher.current = null;
      if (vlc) await localInVlc(connection, item.id);
      if (target && onSelect) onSelect(target); else done();
      return true;
    } catch { setMessage("Progress or player handoff could not be confirmed. Retry saving before closing."); }
    finally { finishing.current = false; if (owner?.active) setBusy(false); }
    return false;
  };
  saveBeforeVlc.current = async () => { if (!await finish()) throw new Error("Progress handoff unconfirmed"); };
  return <section ref={region} className="local-player" tabIndex={0} aria-label={`Player: ${item.title}`}>
    <header className="player-header">
      <span className="player-mark"><Icon name="play" /></span>
      <div className="player-heading">
        {item.series_title && item.series_title !== item.title && !item.title.startsWith(item.series_title + " — ") && <p>{item.series_title}</p>}
        <h2>{item.title}</h2>
      </div>
      <button className="player-close" disabled={busy} onClick={() => void finish()}><Icon name="check" />Save &amp; close player</button>
    </header>
    <div className="player-stage">
      <video ref={video} src={url || undefined} controls preload="metadata" onLoadedMetadata={metadata} onSeeked={seeked}
        onPlaying={() => void playing()} onPause={() => { if (ready.current && !initializing.current && !resuming.current && video.current) publisher.current?.capture(video.current, "pause"); }}
        onEnded={() => { if (ready.current && !resuming.current && video.current) { publisher.current?.capture(video.current, "pause"); setMessage("Playback finished. Saving the final position locally."); } }}
        onRateChange={() => { if (ready.current && !resuming.current && video.current) publisher.current?.capture(video.current, "heartbeat"); }}
        onError={fail} aria-label={`Play ${item.title}`} />
      <PlayerTools media={video} disabled={busy || activating} />
    </div>
    {item.kind === "episode" && <nav className="episode-navigation" aria-label="Episode navigation">
      <button aria-label="← Previous episode" aria-describedby={neighbors.previous ? "player-previous-title" : undefined} disabled={busy || activating || !onSelect || !neighbors.previous} onClick={() => neighbors.previous && void finish(false, neighbors.previous)}>
        <Icon name="arrow" className="episode-back" />
        <span><span className="episode-direction">Previous episode</span>{neighbors.previous && <strong id="player-previous-title">{neighbors.previous.title}</strong>}</span>
      </button>
      <button aria-label="Next episode →" aria-describedby={neighbors.next ? "player-next-title" : undefined} disabled={busy || activating || !onSelect || !neighbors.next} onClick={() => neighbors.next && void finish(false, neighbors.next)}>
        <span><span className="episode-direction">Next episode</span>{neighbors.next && <strong id="player-next-title">{neighbors.next.title}</strong>}</span>
        <Icon name="arrow" />
      </button>
    </nav>}
    {navigationError && item.kind === "episode" && <p className="player-note">Episode navigation could not load. Your current playback is available.</p>}
    <footer className="player-footer">
      <p role="status" className="player-status"><span>{message}</span></p>
      {converted && <p className="player-note">Compatibility playback. Playing a local compatibility copy with stereo audio. Use VLC to play the original file.</p>}
      <div className="player-actions"><button disabled={busy} onClick={() => void finish(true)}>Save &amp; continue in VLC</button><button disabled={busy || activating} onClick={async () => {
        if (!publisher.current || !restored.current || video.current?.error || finishing.current) { setMessage("The saved position is not restored yet. Wait for the file to load or use VLC. Your bookmark is preserved."); return; }
        try { await publisher.current.flush(); if (lifetime.current?.active && !finishing.current) { ready.current = true; setMessage("Pending progress saved. You can continue or close the player."); } } catch { fail(); }
      }}>Retry saving</button></div>
      <PlayerAudio media={video}>
        <p className="player-note">If video or audio is unavailable, you can save your position and continue in VLC.</p>
      </PlayerAudio>
    </footer>
  </section>;
}
