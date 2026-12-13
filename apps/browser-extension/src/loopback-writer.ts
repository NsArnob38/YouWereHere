const MAX_EVENT_BYTES = 16 * 1024;

// The caller retains the serialized v1 event across retries. The destination and
// credential come from the extension, never from the tab that observed playback.
export async function sendPlaybackEvent(port: number, token: string, body: string,
  labels: Partial<Record<"title" | "channel" | "category" | "description", string>> = {}): Promise<number> {
  if (!Number.isInteger(port) || port < 1 || port > 65535 ||
      !/^[a-f0-9]{64}$/.test(token) || token.length !== 64 ||
      body.length === 0 || body.length > MAX_EVENT_BYTES ||
      new TextEncoder().encode(body).length > MAX_EVENT_BYTES) {
    throw new Error("Invalid local writer input");
  }
  const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } as Record<string, string>;
  for (const field of ["title", "channel", "category", "description"] as const) {
    const label = labels[field];
    if (label) headers[`X-MediaMark-YouTube-${field}`] = encodeURIComponent(label);
  }
  const response = await fetch(`http://127.0.0.1:${port}/api/v1/playback-events`, {
    method: "POST",
    headers,
    body,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(5000),
  });
  await response.body?.cancel();
  return response.status;
}
