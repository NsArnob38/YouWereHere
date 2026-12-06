import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";

// Audio output checks never touch playback sessions, position or source files.
export function PlayerAudio({ media, children }: { media: RefObject<HTMLVideoElement | null>; children?: ReactNode }) {
  const [testing, setTesting] = useState(false), [message, setMessage] = useState("");
  const context = useRef<AudioContext | null>(null);
  useEffect(() => {
    const element = media.current;
    if (!element) return;
    return () => { void context.current?.close().catch(() => {}); };
  }, [media]);
  const testSound = async () => {
    setTesting(true); setMessage("");
    let audio: AudioContext | null = null;
    try {
      audio = new AudioContext(); context.current = audio;
      await audio.resume();
      const tone = audio.createOscillator(), gain = audio.createGain();
      tone.frequency.value = 440;
      gain.gain.setValueAtTime(0, audio.currentTime);
      gain.gain.linearRampToValueAtTime(.06, audio.currentTime + .03);
      gain.gain.setValueAtTime(.06, audio.currentTime + .35);
      gain.gain.linearRampToValueAtTime(0, audio.currentTime + .4);
      tone.connect(gain); gain.connect(audio.destination);
      await new Promise<void>(resolve => { tone.onended = () => resolve(); tone.start(); tone.stop(audio!.currentTime + .45); });
      setMessage("Test tone sent. If you heard it but the file is silent, use Save & continue in VLC: its audio format may not play in MediaMark. If you heard nothing, check MediaMark in Windows Volume mixer and your output device.");
    } catch {
      setMessage("The sound test could not start. Check MediaMark in Windows Volume mixer and your output device, or continue in VLC.");
    } finally {
      if (audio && audio.state !== "closed") await audio.close().catch(() => {});
      if (context.current === audio) context.current = null;
      setTesting(false);
    }
  };
  return <details className="player-audio"><summary>Sound troubleshooting</summary>
    {children}
    <button disabled={testing} onClick={() => void testSound()}>{testing ? "Testing sound…" : "Test sound"}</button>
    {message && <p role="status">{message}</p>}
  </details>;
}
