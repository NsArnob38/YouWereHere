import { invoke, isTauri } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";
import { checkApiReadiness, type ApiConnection } from "./api";

type LifecycleStatus = {
  phase: "starting" | "ready" | "failed" | "stopped";
  error_code: string | null;
};

export function LocalServiceStatus({ onConnection, compact = false }: { onConnection?: (connection: ApiConnection | null) => void; compact?: boolean }) {
  const native = isTauri();
  const [phase, setPhase] = useState<LifecycleStatus["phase"]>("starting");
  const [storageError, setStorageError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!native) return;
    let active = true;
    let pending = false;
    let connection: ApiConnection | null = null;
    let request: AbortController | null = null;
    const refresh = async () => {
      if (pending) return;
      pending = true;
      try {
        const status = await invoke<LifecycleStatus>("sidecar_status");
        if (!active) return;
        setStorageError(status.error_code);
        if (status.phase === "ready") {
          connection ??= await invoke<ApiConnection>("api_bootstrap");
          if (!active) return;
          request = new AbortController();
          const timeout = window.setTimeout(() => request?.abort(), 1500);
          try {
            await checkApiReadiness(connection, request.signal);
            if (active) { setPhase("ready"); onConnection?.(connection); }
          } finally {
            window.clearTimeout(timeout);
            request = null;
          }
        } else {
          connection = null;
          onConnection?.(null);
          setPhase(status.phase);
        }
      } catch {
        connection = null;
        if (active) { setPhase("failed"); onConnection?.(null); }
      } finally {
        pending = false;
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 1000);
    return () => {
      active = false;
      connection = null;
      request?.abort();
      window.clearInterval(timer);
    };
  }, [native, onConnection, retry]);

  const label = !native ? "Desktop preview" : {
    starting: "Starting…",
    ready: "Ready",
    failed: storageError === "storage_in_use"
      ? "This data folder is already open in MediaMark. Close the other instance."
      : storageError === "storage_unavailable"
        ? "Local storage is unavailable. Review the recovery guide."
        : "Unavailable. Restart MediaMark to try again.",
    stopped: "Stopped",
  }[phase];

  return (
    <div className={compact ? `service-status service-${native ? phase : "preview"}` : "mt-6 border-t border-white/15 pt-5"}>
      <p className="text-sm text-zinc-300">Local service</p>
      <p role="status" className="mt-1 font-medium text-emerald-300">{label}</p>
      {native && phase === "failed" && <button className="mt-3 rounded-lg border border-white/30 px-4 py-2" onClick={async () => {
        setPhase("starting"); onConnection?.(null);
        try { await invoke("restart_sidecar"); setRetry(n => n + 1); }
        catch { setPhase("failed"); }
      }}>Restart local service</button>}
    </div>
  );
}
