const downloadLimit = 768 * 1024;
const coverLimit = 16 * 1024;
const supportedTypes = new Set(["image/jpeg", "image/png", "image/webp", "image/avif"]);

export async function prepareEpisodeCover(source: string, origin: string) {
  if (source.length > 2048) return null;
  const url = new URL(source, origin);
  if (url.origin !== origin || url.username || url.password || url.protocol !== "https:") return null;

  const response = await fetch(url, {
    cache: "force-cache", credentials: "omit", redirect: "error",
    referrerPolicy: "no-referrer", signal: AbortSignal.timeout(2500),
  });
  const type = response.headers.get("content-type")?.split(";")[0].toLowerCase() ?? "";
  if (!response.ok || !response.body || !supportedTypes.has(type)) {
    await response.body?.cancel();
    return null;
  }
  const bytes = new Uint8Array(downloadLimit);
  const reader = response.body.getReader();
  let size = 0;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      if (size + chunk.value.byteLength > bytes.length) return null;
      bytes.set(chunk.value, size);
      size += chunk.value.byteLength;
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  if (!size) return null;
  const image = await createImageBitmap(new Blob([bytes.subarray(0, size)], { type }));
  try {
    if (image.width < 40 || image.height < 40) return null;
    for (const maxDimension of [320, 200]) {
      const scale = Math.min(1, maxDimension / Math.max(image.width, image.height));
      const canvas = new OffscreenCanvas(Math.round(image.width * scale), Math.round(image.height * scale));
      const context = canvas.getContext("2d", { alpha: false });
      if (!context) return null;
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      const cover = await canvas.convertToBlob({ type: "image/jpeg", quality: 0.72 });
      if (cover.type === "image/jpeg" && cover.size <= coverLimit) return cover;
    }
    return null;
  } finally {
    image.close();
  }
}
