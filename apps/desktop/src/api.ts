export type ApiConnection = { base_url: string; token: string };

export async function checkApiReadiness(connection: ApiConnection, signal: AbortSignal): Promise<void> {
  const url = new URL(connection.base_url);
  if (
    url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !url.port ||
    url.username || url.password || url.pathname !== "/" || url.search || url.hash ||
    !/^[0-9a-f]{64}$/.test(connection.token)
  ) throw new Error("Invalid local API connection");
  const response = await fetch(`${url.origin}/api/v1/ready`, {
    method: "GET",
    headers: { Authorization: `Bearer ${connection.token}` },
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal,
  });
  if (!response.ok) throw new Error("Local API is unavailable");
  const body: unknown = await response.json();
  if (
    typeof body !== "object" || body === null || !("status" in body) || body.status !== "ready" ||
    !("components" in body) || typeof body.components !== "object" || body.components === null ||
    !("api" in body.components) || body.components.api !== "ready"
  ) throw new Error("Local API is not ready");
}
