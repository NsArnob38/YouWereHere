import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { openLocalStream } from "./localStream";
import { apiGet, type ApiConnection } from "./api";

const mocks = vi.hoisted(() => ({ supported: vi.fn(), config: null as Record<string, unknown> | null,
  handler: null as ((event: string, data: { fatal: boolean }) => void) | null,
  attach: vi.fn(), load: vi.fn(), destroy: vi.fn() }));
vi.mock("hls.js", () => ({ default: class {
  static isSupported = mocks.supported;
  static Events = { ERROR: "error" };
  constructor(config: Record<string, unknown>) { mocks.config = config; }
  on(_event: string, handler: typeof mocks.handler) { mocks.handler = handler; }
  loadSource = mocks.load; attachMedia = mocks.attach; destroy = mocks.destroy;
} }));
vi.mock("./api", () => ({ apiGet: vi.fn() }));
const connection: ApiConnection = { base_url: "http://127.0.0.1:43210", token: "a".repeat(64) };
const asset = "00000000-0000-4000-8000-000000000001", stream = "00000000-0000-4000-8000-000000000002";
const root = `${connection.base_url}/api/v1/local-media/${asset}/stream/${stream}`;
beforeEach(() => { vi.stubGlobal("MediaSource", class {}); mocks.supported.mockReturnValue(true); vi.mocked(apiGet).mockResolvedValue({ streaming: true, stream_id: stream }); });
afterEach(() => { vi.unstubAllGlobals(); vi.resetAllMocks(); mocks.config = null; mocks.handler = null; });

it("keeps unsupported runtimes and compatible files on the direct/fallback path", async () => {
  vi.stubGlobal("MediaSource", undefined);
  expect(await openLocalStream(connection, asset)).toBeNull(); expect(apiGet).not.toHaveBeenCalled();
  vi.stubGlobal("MediaSource", class {}); vi.mocked(apiGet).mockResolvedValue({ streaming: false });
  expect(await openLocalStream(connection, asset)).toBeNull(); expect(mocks.attach).not.toHaveBeenCalled();
});

it("uses the saved timeline and restricts bearer headers to its exact local URLs", async () => {
  const player = await openLocalStream(connection, asset), failed = vi.fn();
  player!.attach(document.createElement("video"), 240, failed);
  expect(mocks.config).toMatchObject({ enableWorker: false, startPosition: 240, maxBufferLength: 12 });
  expect(mocks.load).toHaveBeenCalledWith(`${root}/index.m3u8`);
  const setup = mocks.config!.xhrSetup as (xhr: XMLHttpRequest, url: string) => void;
  const xhr = { readyState: 0, open: vi.fn(), setRequestHeader: vi.fn() } as unknown as XMLHttpRequest;
  setup(xhr, `${root}/segment/40.ts`);
  expect(xhr.setRequestHeader).toHaveBeenCalledWith("Authorization", `Bearer ${connection.token}`);
  for (const bad of ["https://example.invalid/segment/40.ts", `${root}/segment/40.ts?token=private`, `${root}/../other/index.m3u8`]) expect(() => setup(xhr, bad)).toThrow();
  expect(xhr.setRequestHeader).toHaveBeenCalledTimes(1);
  await player!.close(); await player!.close();
  expect(mocks.destroy).toHaveBeenCalledTimes(1);
  expect(apiGet).toHaveBeenLastCalledWith(connection, `/api/v1/local-media/${asset}/stream/${stream}/close`, expect.any(AbortSignal), "POST");
  mocks.handler?.("error", { fatal: true }); expect(failed).not.toHaveBeenCalled();
});

it("keeps failed cancellation retryable instead of acknowledging a failed close", async () => {
  const player = await openLocalStream(connection, asset);
  vi.mocked(apiGet).mockRejectedValueOnce(new Error("synthetic failure"));
  await expect(player!.close()).rejects.toThrow();
  vi.mocked(apiGet).mockResolvedValue({ status: "closed" });
  await expect(player!.close()).resolves.toBeUndefined();
});

it("rejects invalid stream identities before creating a media engine", async () => {
  vi.mocked(apiGet).mockResolvedValue({ streaming: true, stream_id: "../../private" });
  await expect(openLocalStream(connection, asset)).rejects.toThrow();
  expect(mocks.attach).not.toHaveBeenCalled();
});
