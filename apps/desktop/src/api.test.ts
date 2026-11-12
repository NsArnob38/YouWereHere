import { afterEach, expect, it, vi } from "vitest";
import { checkApiReadiness, getMediaPage } from "./api";

afterEach(() => vi.unstubAllGlobals());

it("uses an authenticated local request without cookies, redirects or persistent storage", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    status: "ready", components: { api: "ready", storage: "ready" },
  }) });
  vi.stubGlobal("fetch", fetchMock);
  const signal = new AbortController().signal;
  await checkApiReadiness({ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }, signal);
  expect(fetchMock).toHaveBeenCalledWith("http://127.0.0.1:43123/api/v1/ready", expect.objectContaining({
    headers: { Authorization: `Bearer ${"a".repeat(64)}` }, credentials: "omit",
    redirect: "error", cache: "no-store", signal,
  }));
});

it.each(["https://example.invalid", "http://localhost:43123", "http://127.0.0.1:43123/other"])(
  "rejects an unexpected API destination before sending a credential: %s", async (base_url) => {
    vi.stubGlobal("fetch", vi.fn());
    await expect(checkApiReadiness({ base_url, token: "a".repeat(64) }, new AbortController().signal)).rejects.toThrow();
    expect(fetch).not.toHaveBeenCalled();
  },
);

it("rejects a successful HTTP response with an invalid readiness shape", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: "ok" }) }));
  await expect(checkApiReadiness({ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }, new AbortController().signal)).rejects.toThrow();
});

it("does not accept API-only readiness without healthy storage", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    status: "ready", components: { api: "ready", storage: "not_configured" },
  }) }));
  await expect(checkApiReadiness({ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }, new AbortController().signal)).rejects.toThrow();
});

it.each([-1, "5400000", 1.5])("rejects an invalid duration before rendering a progress bar: %s", async duration_ms => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [{
    playable_id: "synthetic", device_id: "device", title: "Synthetic", identity_status: "provisional",
    position_ms: 12000, completed: false, duration_ms,
  }], next_cursor: null }) }));
  await expect(getMediaPage({ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }, "progress", null, new AbortController().signal)).rejects.toThrow("Invalid media response");
});
