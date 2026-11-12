import { useEffect, useState } from "react";
import { getMediaPage, type ApiConnection, type MediaPage } from "./api";

export function useMediaFeed(connection: ApiConnection | null, kind: "sessions" | "progress", enabled = true) {
  const [cursor, setCursor] = useState<string | null>(null);
  const [page, setPage] = useState<MediaPage | null>(null);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    setPage(null); setFailed(false);
    if (!connection || !enabled) return;
    let active = true, pending = false;
    let controller: AbortController | null = null;
    const refresh = async () => {
      if (pending) return;
      pending = true; controller = new AbortController();
      const timeout = window.setTimeout(() => controller?.abort(), 3000);
      try {
        const result = await getMediaPage(connection, kind, cursor, controller.signal);
        if (active) { setPage(result); setFailed(false); }
      } catch { if (active) { setPage(null); setFailed(true); } }
      finally { window.clearTimeout(timeout); pending = false; }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 2000);
    return () => { active = false; controller?.abort(); window.clearInterval(interval); };
  }, [connection, kind, cursor, revision, enabled]);
  return { page, failed, cursor, setCursor, retry: () => setRevision(n => n + 1) };
}
