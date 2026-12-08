import { useEffect, useState } from "react";
import { apiGet, type ApiConnection } from "./api";
import { Icon } from "./Icon";

const path = "/api/v1/connectors/youtube";

export function YouTubeConnection({ connection }: { connection: ApiConnection }) {
  const [approved, setApproved] = useState<string | null>();
  const [needsRepair, setNeedsRepair] = useState(false);
  const [bundled, setBundled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    void apiGet(connection, path, request.signal).then(value => {
      if (request.signal.aborted) return;
      if (typeof value === "object" && value && "extension_id" in value &&
          (value.extension_id === null || typeof value.extension_id === "string")) {
        setApproved(value.extension_id);
        setNeedsRepair(value.extension_id !== null && "connected" in value && value.connected === false);
        setBundled("bundled" in value && value.bundled === true);
      }
    }).catch(() => {
      if (!request.signal.aborted) setNotice("YouTube pairing status is unavailable.");
    });
    return () => request.abort();
  }, [connection, revision]);

  return <section className="connector-panel" aria-labelledby="youtube-connection-title">
    <span className="connector-symbol"><Icon name="play" /></span>
    <h2 id="youtube-connection-title" className="mt-6 text-lg font-medium">YouTube</h2>
    <p className="mt-3 text-zinc-300">The bundled Chrome extension connects automatically while MediaMark is open. Enable tracking from its Chrome popup to save watch progress.</p>
    <p className="mt-3" role="status" aria-label="YouTube connection status">{notice}</p>
    {approved === undefined && <button type="button" onClick={() => setRevision(value => value + 1)}>Reload YouTube status</button>}
    {approved === null && bundled && <button type="button" className="mt-4" disabled={busy} onClick={async () => {
      setBusy(true);
      setNotice("");
      try {
        await apiGet(connection, path + "/connect", AbortSignal.timeout(5000), "POST");
        setNotice("Bundled extension is ready to connect.");
        setRevision(value => value + 1);
      } catch {
        setNotice("Could not allow the bundled extension. Check the MediaMark installation.");
      } finally { setBusy(false); }
    }}>Allow Chrome connection</button>}
    {approved === null && <details className="mt-4" open={!bundled}>
      <summary>Connect another unpacked copy</summary>
      <form className="mt-3 space-y-4" onSubmit={async event => {
      event.preventDefault();
      const extension = String(new FormData(event.currentTarget).get("extension_id")).trim();
      setBusy(true);
      setNotice("");
      try {
        await apiGet(connection, path + "/remember", AbortSignal.timeout(5000), "POST", { extension_id: extension });
        setApproved(extension);
        setNeedsRepair(false);
        setNotice("Extension approved.");
      } catch {
        setNotice("Could not approve the extension. Check its ID and connection status.");
        setRevision(value => value + 1);
      } finally { setBusy(false); }
    }}>
      <label className="block">Chrome extension ID
        <input className="mt-2 block w-full rounded-lg border border-white/30 bg-zinc-900 px-3 py-2"
          name="extension_id" pattern="[a-p]{32}" maxLength={32} required autoComplete="off" spellCheck={false} />
      </label>
      <button disabled={busy}>Approve YouTube extension</button>
      </form>
    </details>}
    {approved && <>
      <p className="mt-3">{needsRepair
        ? "Saved approval could not be restored. Disconnect and approve the extension again."
        : "Ready for Chrome. The extension popup shows whether automatic tracking is on."}</p>
      <button type="button" className="mt-4" disabled={busy} onClick={async () => {
        setBusy(true);
        try {
          await apiGet(connection, path + "/disconnect", AbortSignal.timeout(5000), "POST");
          setApproved(null);
          setNotice("YouTube extension disconnected.");
        } catch {
          setNotice("Could not disconnect the extension. Try again.");
        } finally { setBusy(false); }
      }}>Disconnect YouTube extension</button>
    </>}
  </section>;
}
