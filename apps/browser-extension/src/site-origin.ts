export function episodeSite(value: string | undefined) {
  if (!value) return null;
  const url = new URL(value);
  const host = url.hostname;
  // Keep this feature separate from the existing YouTube connector.
  if (url.protocol !== "https:" || url.port || url.username || url.password ||
      host === "youtube.com" || host.endsWith(".youtube.com") || host === "youtu.be" ||
      !/^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*$/.test(host)) return null;
  return { host, origin: url.origin, match: url.origin + "/*", id: "mediamark-episode-" + host };
}
