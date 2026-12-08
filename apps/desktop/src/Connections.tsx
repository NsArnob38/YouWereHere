import { useEffect, useRef, useState } from "react";
import { useFormFocus } from "./formFeedback";
import { Icon } from "./Icon";
import { YouTubeConnection } from "./YouTubeConnection";
import { disableVlc, enableVlc, getVlcStatus, setupAutomaticVlc, startAutomaticVlc,
  forgetAutomaticVlc, LocalApiError, type ApiConnection, type VlcStatus } from "./api";

const errors: Record<string, string> = {
  authentication_failed: "VLC rejected the password. Disconnect and enter it again.",
  unsupported_version: "This adapter currently supports VLC 3.0.23 with HTTP API 3.",
  loopback_required: "Restart VLC with its HTTP interface bound to 127.0.0.1.",
  ambiguous_endpoint: "Use one VLC endpoint bound to 127.0.0.1 on this port.",
  wrong_endpoint_owner: "The selected port belongs to another application.",
  vlc_unavailable: "Waiting for VLC. Open it normally; tracking reconnects automatically.",
  close_vlc_for_setup: "Close every VLC window, then submit setup again. This is needed only when changing setup.",
  vlc_password_setup_required: "Enter the password already saved in VLC. If none is saved, set one once in VLC: Preferences > Show settings: All > Interface > Main interfaces > Lua > Lua HTTP password. Save, close VLC, then try again.",
  vlc_preferences_unavailable: "VLC preferences are unavailable. Open VLC once, save its HTTP password in Preferences, then close it before setup.",
  vlc_preferences_ambiguous: "VLC has duplicate HTTP settings. Resolve them in VLC preferences before setup.",
  credential_store_unavailable: "Windows Credential Manager is unavailable. Automatic setup was not completed.",
  saved_credential_missing: "The saved VLC password is missing. Complete setup again.",
  automatic_settings_invalid: "Remembered setup could not be read. Complete setup again to restore automatic tracking.",
  automatic_settings_unavailable: "Remembered setup could not be saved. Check local storage and retry.",
  automatic_setup_unavailable: "VLC setup could not verify that the player is closed. Close VLC and retry.",
  local_file_required: "Open a local file. Network media is not tracked by this adapter.",
  current_item_unavailable: "VLC's current file could not be identified. Waiting for a fresh observation.",
  observation_changed: "VLC changed during the read. Waiting for a consistent observation.",
  storage_unavailable: "Progress could not be saved. Pending evidence is being retried.",
};

export function Connections({ connection }: { connection: ApiConnection }) {
  const [status, setStatus] = useState<VlcStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const focus = useFormFocus();
  const [revision, setRevision] = useState(0);
  const [remember, setRemember] = useState(true);
  const automatic = status?.automatic_enabled !== undefined;
  const operation = async (
    origin: HTMLElement, action: () => Promise<void>, success: string, fallback: string,
    retry: () => HTMLElement | null = () => origin,
  ) => {
    setBusy(true); setMessage(""); setErrorMessage("");
    try {
      await action();
      setMessage(success);
      focus({ origin, destination: () => heading.current });
    } catch (error) {
      setErrorMessage(error instanceof LocalApiError ? errors[error.code] ?? fallback : fallback);
      focus({ origin, destination: () => {
        const target = retry();
        return target?.isConnected ? target : heading.current;
      } });
    } finally { setBusy(false); setRevision(n => n + 1); }
  };
  useEffect(() => {
    let active = true, pending = false;
    let controller: AbortController | null = null;
    const refresh = async () => {
      if (pending) return;
      pending = true; controller = new AbortController();
      const timeout = window.setTimeout(() => controller?.abort(), 2500);
      try {
        const next = await getVlcStatus(connection, controller.signal);
        if (active) { setStatus(next); setFailed(false); }
      } catch { if (active) setFailed(true); }
      finally { pending = false; window.clearTimeout(timeout); }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 2000);
    return () => { active = false; controller?.abort(); window.clearInterval(interval); };
  }, [connection, revision]);
  return <section className="connections-page" aria-labelledby="connections-title">
    <div className="page-heading"><div><p className="eyebrow">KEEP YOUR PLAYERS CLOSE</p><h1 id="connections-title">Connections<span className="greeting-dot">.</span></h1><p>Your players, connected on your terms.</p></div><span className="page-label"><Icon name="shield" /> Private & local</span></div>
    <div className="connector-panel"><span className="connector-symbol"><Icon name="play" /></span>
    <h2 ref={heading} tabIndex={-1} className="mt-6 text-lg font-medium">VLC</h2>
    <p className="mt-3 text-zinc-300">{automatic
      ? "Set up once, then open VLC normally. While MediaMark is open, it detects playback and saves the filename, folder and progress locally. Your choice is remembered after restarting MediaMark."
      : "Enable VLC's HTTP interface on 127.0.0.1, then connect here to save playback progress. Tracking ends when you disconnect or close MediaMark."}</p>
    {failed ? <p role="alert" className="mt-4">Connection status is unavailable. <button className="underline" onClick={() => setRevision(n => n + 1)}>Retry status</button></p>
      : <p className="mt-4 text-emerald-300">{status ? `VLC: ${status.enabled && status.error_code === "vlc_unavailable" ? "waiting" : status.state}${status.last_playback_state ? ` · ${status.last_playback_state}` : ""}` : "Loading connection status…"}</p>}
    {status?.error_code && <p className="mt-3 text-zinc-300">{errors[status.error_code] ?? "The connector could not complete its last operation. Check VLC and reconnect."}</p>}
    {status?.setup_error && <p role="alert" className="mt-3">{errors[status.setup_error] ?? "Automatic setup needs attention. Complete setup again."}</p>}
    {automatic && <p className="mt-3 text-sm text-zinc-300">Automatic tracking: {status?.automatic_enabled ? "on" : "off"}. Saved password: {status?.credential_saved ? "yes" : "no"}.</p>}
    {status?.last_observed_at && <p className="mt-3 text-sm text-zinc-300">Last saved observation: {new Date(status.last_observed_at).toLocaleTimeString()}</p>}
    <p role="status" aria-label="VLC status" className={message ? "mt-3" : "sr-only"}>{message}</p>
    <p role="alert" className={errorMessage ? "mt-3" : "sr-only"}>{errorMessage}</p>
    {status?.enabled || status?.automatic_enabled ? <button disabled={busy} className="mt-5 rounded-lg border border-white/30 px-4 py-2"
      onClick={event => void operation(event.currentTarget, () => disableVlc(connection),
        status?.automatic_enabled ? "Automatic tracking paused." : "VLC disconnected.",
        "Disconnect did not finish. Retry shortly and check status.")}>
      {status?.automatic_enabled ? "Pause automatic tracking" : "Disconnect VLC"}</button> : null}
    {automatic && status?.credential_saved && !status.enabled && <button disabled={busy} className="mt-5 ml-3 rounded-lg border border-white/30 px-4 py-2"
      onClick={event => void operation(event.currentTarget, () => startAutomaticVlc(connection), "Automatic tracking enabled.", "Could not restart automatic tracking. Complete setup again.")}>Enable automatic tracking</button>}
    {automatic && status?.credential_saved && <button disabled={busy} className="mt-5 ml-3 rounded-lg border border-white/30 px-4 py-2"
      onClick={event => void operation(event.currentTarget, () => forgetAutomaticVlc(connection), "Saved VLC connection forgotten.", "Could not remove the saved credential. Retry shortly.")}>Forget saved connection</button>}
    {status && !failed && !status.enabled && <form className="mt-5 space-y-4" onSubmit={async event => {
        event.preventDefault();
        const editor = event.currentTarget;
        const form = new FormData(editor);
        const port = Number(form.get("port")), password = String(form.get("password"));
        event.currentTarget.reset(); // Clear the DOM immediately, including on failed submission.
        const rememberConnection = automatic && remember;
        await operation(editor, () => rememberConnection ? setupAutomaticVlc(connection, port, password) : enableVlc(connection, port, password),
          rememberConnection ? "Automatic tracking set up. Open VLC normally to start tracking." : "VLC connection started. Check the status above.",
          "Could not start the connection. Check the local service and try again.",
          () => editor.querySelector('input[name="password"]'));
      }}>
        <fieldset disabled={busy} className="space-y-4">
        {automatic && <label className="block"><input type="checkbox" checked={remember} onChange={event => setRemember(event.target.checked)} /> Remember and reconnect automatically</label>}
        {automatic && remember && <p className="text-sm text-zinc-300">One-time setup: close VLC first. This enables VLC's HTTP interface on 127.0.0.1 for normal launches, preserves its existing password and other interfaces, and saves MediaMark's password copy in Windows Credential Manager. File paths and playback history stay on this device. Pausing or forgetting stops collection; VLC's interface settings stay enabled.</p>}
        <label className="block">VLC HTTP port<input className="mt-2 block rounded-lg border border-white/30 bg-zinc-900 px-3 py-2" type="number" name="port" min={1} max={65535} required defaultValue={status.port} /></label>
        <label className="block">VLC HTTP password<input className="mt-2 block w-full rounded-lg border border-white/30 bg-zinc-900 px-3 py-2" type="password" name="password" minLength={1} maxLength={256} required autoComplete="off" /></label>
        {(!automatic || !remember) && <p className="text-sm text-zinc-300">Use an already configured loopback VLC interface. This password stays in memory for this session and does not replace a saved credential. Automatic tracking is paused until you enable it again.</p>}
        </fieldset>
        <button disabled={busy} className="rounded-lg border border-white/30 px-4 py-2">{busy ? "Connecting…" : automatic && remember ? "Set up automatic tracking" : "Connect VLC"}</button>
      </form>}
    <p className="mt-6 text-sm text-zinc-300">Stopped playback preserves the last observed position. Use Resume in VLC on a saved file to open and verify its position. Completion is not inferred from stopping.</p>
    </div>
    <YouTubeConnection key={connection.base_url} connection={connection} />
  </section>;
}
