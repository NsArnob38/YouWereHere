import { useEffect, useRef, useState, type RefObject } from "react";
import { subtitleVtt } from "./subtitles";
import { formatPosition } from "./Dashboard";
import { Icon } from "./Icon";

export function PlayerTools({ media, disabled }: { media: RefObject<HTMLVideoElement | null>; disabled: boolean }) {
  const [speed, setSpeed] = useState(1), [time, setTime] = useState(0), [duration, setDuration] = useState(0), [available, setAvailable] = useState(false);
  const [notice, setNotice] = useState(""), [caption, setCaption] = useState(""), [captionOn, setCaptionOn] = useState(true);
  const file = useRef<HTMLInputElement>(null), track = useRef<HTMLTrackElement | null>(null), captionUrl = useRef("");
  const captionGeneration = useRef(0);
  const locked = useRef(disabled); locked.current = disabled;
  const seek = (delta: number) => {
    const video = media.current;
    if (!video || locked.current || video.readyState < 1 || !Number.isFinite(video.duration)) return;
    video.currentTime = Math.max(0, Math.min(video.duration, video.currentTime + delta));
  };
  useEffect(() => {
    const video = media.current; if (!video) return;
    const sync = () => { setAvailable(video.readyState >= 1); setSpeed(video.playbackRate); setTime(video.currentTime); setDuration(Number.isFinite(video.duration) ? video.duration : 0); };
    const keys = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.defaultPrevented || locked.current || event.altKey || event.ctrlKey || event.metaKey || target.closest("video,input,select,textarea,button,[contenteditable],summary")) return;
      let used = true;
      switch (event.key.toLowerCase()) {
        case " ": case "k": if (video.paused) void video.play().catch(() => setNotice("Press the player's Play control to start.")); else video.pause(); break;
        case "arrowleft": case "j": seek(-10); break;
        case "arrowright": case "l": seek(10); break;
        case "m": video.muted = !video.muted; break;
        case "f": if (document.fullscreenElement) void document.exitFullscreen().catch(() => {}); else void video.requestFullscreen?.().catch(() => setNotice("Fullscreen is unavailable.")); break;
        default: used = false;
      }
      if (used) event.preventDefault();
    };
    sync(); for (const name of ["loadedmetadata", "timeupdate", "durationchange", "ratechange", "emptied"]) video.addEventListener(name, sync);
    // Scope shortcuts to this player's focused region, never the entire app.
    const region = video.closest(".local-player"); region?.addEventListener("keydown", keys as EventListener);
    return () => { captionGeneration.current++; for (const name of ["loadedmetadata", "timeupdate", "durationchange", "ratechange", "emptied"]) video.removeEventListener(name, sync); region?.removeEventListener("keydown", keys as EventListener); track.current?.remove(); if (captionUrl.current) URL.revokeObjectURL(captionUrl.current); };
  }, [media]);
  return <div className="player-tools">
    <div className="player-tool-row">
      <div className="player-tool-group">
      <button disabled={disabled || !available} onClick={() => seek(-10)} aria-label="Back 10 seconds">↶ 10s</button><button disabled={disabled || !available} onClick={() => seek(10)} aria-label="Forward 10 seconds">10s ↷</button>
      <label>Speed<select aria-label="Playback speed" disabled={disabled || !available} value={speed} onChange={event => { if (media.current) media.current.playbackRate = Number(event.target.value); }}>{[.5, .75, 1, 1.25, 1.5, 2].map(rate => <option key={rate} value={rate}>{rate}×</option>)}</select></label>
      </div>
      <div className="player-tool-group">
      {document.pictureInPictureEnabled && <button disabled={disabled || !available} onClick={async () => { try { if (document.pictureInPictureElement) await document.exitPictureInPicture(); else await media.current?.requestPictureInPicture(); } catch { setNotice("Picture-in-picture is unavailable for this file or desktop runtime."); } }}>Picture in picture</button>}
      <button disabled={disabled || !available} onClick={() => file.current?.click()}>Load subtitles</button>
      </div>
      <input ref={file} aria-label="Subtitle file" type="file" hidden accept=".srt,.vtt" onChange={async event => {
        const selected = event.target.files?.[0]; event.target.value = ""; if (!selected) return;
        const generation = ++captionGeneration.current;
        try {
          if (selected.size > 1024 * 1024 || !/\.(srt|vtt)$/i.test(selected.name)) throw new Error("Invalid subtitles");
          const content = subtitleVtt(await selected.text());
          const video = media.current; if (!video || !video.isConnected || generation !== captionGeneration.current) return;
          track.current?.remove(); if (captionUrl.current) URL.revokeObjectURL(captionUrl.current);
          const url = URL.createObjectURL(new Blob([content], { type: "text/vtt" })); captionUrl.current = url;
          const element = document.createElement("track"); element.kind = "subtitles"; element.label = "Local subtitles"; element.srclang = "und"; element.src = url; element.default = true;
          video.append(element); element.track.mode = "showing"; track.current = element;
          setCaption(selected.name); setCaptionOn(true); setNotice("Local subtitles loaded for this playback session.");
        } catch { if (generation === captionGeneration.current) setNotice("Could not load subtitles. Choose a valid UTF-8 SRT or VTT file under 1 MB."); }
      }} />
    </div>
    {caption && <div className="caption-controls"><span>{caption}</span><button onClick={() => { if (track.current) track.current.track.mode = captionOn ? "disabled" : "showing"; setCaptionOn(!captionOn); }}>{captionOn ? "Hide subtitles" : "Show subtitles"}</button><button onClick={() => { captionGeneration.current++; track.current?.remove(); track.current = null; URL.revokeObjectURL(captionUrl.current); captionUrl.current = ""; setCaption(""); }}>Remove subtitles</button></div>}
    <div className="player-tool-meta">
      <div className="player-time"><Icon name="clock" /><strong>{formatPosition(Math.floor(time * 1000))}</strong>
        {duration > 0 && <><span>/ {formatPosition(Math.floor(duration * 1000))}</span>
        <span className="player-remaining">{formatPosition(Math.max(0, Math.floor((duration - time) * 1000)))} left</span></>}
      </div>
      <details className="player-shortcuts"><summary>Keyboard shortcuts</summary><p>Focus the player region: Space / K — play or pause · J / ← — back 10s · L / → — forward 10s · M — mute · F — fullscreen. Video controls keep their native keys. Shortcuts stay inactive while editing fields or buttons.</p></details>
    </div>
    {notice && <p role="status">{notice}</p>}
  </div>;
}
