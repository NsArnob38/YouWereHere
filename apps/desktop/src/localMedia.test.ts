import { afterEach, expect, it, vi } from "vitest";
import { observeLocal, PlayerPublisher } from "./localMedia";
import * as api from "./api";

const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
afterEach(() => vi.restoreAllMocks());

it("retries the same pending sample ID/body after an uncertain acknowledgement", async () => {
  const request = vi.spyOn(api, "apiGet").mockRejectedValueOnce(new Error("lost ack")).mockResolvedValue({ status: "accepted" });
  const failed = vi.fn();
  const publisher = new PlayerPublisher(connection, "session", failed, () => 1000, () => "00000000-0000-4000-8000-000000000000");
  publisher.capture({ currentTime: 12, duration: 60, paused: true, playbackRate: 1 } as HTMLVideoElement, "pause");
  await vi.waitFor(() => expect(failed).toHaveBeenCalledOnce());
  await publisher.flush();
  expect(request).toHaveBeenCalledTimes(2);
  expect(request.mock.calls[0][4]).toEqual(request.mock.calls[1][4]);
  expect(request.mock.calls[0][4]).toMatchObject({ event_id: "00000000-0000-4000-8000-000000000000", sequence: 0, position_ms: 12000, state: "paused" });
});

it("bounds queued observations and stops playback through its failure callback", async () => {
  let resolve!: (value: unknown) => void;
  vi.spyOn(api, "apiGet").mockImplementation(() => new Promise(done => { resolve = done; }));
  const failed = vi.fn();
  const publisher = new PlayerPublisher(connection, "session", failed);
  for (let i = 0; i < 33; i++) publisher.capture({ currentTime: i, duration: 60, paused: false, playbackRate: 1 } as HTMLVideoElement, "heartbeat");
  expect(failed).toHaveBeenCalledOnce();
  // Let the current request finish; the test does not create timers or external I/O.
  resolve({ status: "accepted" });
});

it("publishes no private path in the observation body", async () => {
  const request = vi.spyOn(api, "apiGet").mockResolvedValue({ status: "accepted" });
  await observeLocal(connection, "session", { event_id: "id", sequence: 0, elapsed_ms: 0, kind: "pause", state: "paused", position_ms: 0, duration_ms: 1000, rate: 1 });
  expect(JSON.stringify(request.mock.calls[0][4])).not.toMatch(/path|title|token/);
});
