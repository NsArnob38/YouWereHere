import { act, fireEvent, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { LocalPlayer } from "./LocalPlayer";
import { closeLocal, episodeNeighbors, PlayerPublisher, mediaUrl, prepareLocal, startLocal, type PlayerSession } from "./localMedia";
import { openLocalStream, type LocalStream } from "./localStream";

vi.mock("./localStream", () => ({ openLocalStream: vi.fn() }));

vi.mock("./localMedia", () => ({
  episodeNeighbors: vi.fn().mockResolvedValue({ previous: null, next: null }), PlayerPublisher: vi.fn(), mediaUrl: vi.fn(), prepareLocal: vi.fn().mockResolvedValue(false), startLocal: vi.fn(), closeLocal: vi.fn(), localInVlc: vi.fn(),
}));
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); });
beforeEach(() => {
  vi.mocked(openLocalStream).mockResolvedValue(null);
  vi.mocked(episodeNeighbors).mockResolvedValue({ previous: null, next: null });
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});

it("settles a late stream allocation and cancels it before acknowledging player close", async () => {
  const allocated = deferred<LocalStream | null>(), close = vi.fn().mockResolvedValue(undefined), attach = vi.fn();
  const fixture = playerFixture();
  vi.mocked(openLocalStream).mockReturnValue(allocated.promise);
  await act(async () => {});
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save & close player" })); });
  expect(fixture.done).not.toHaveBeenCalled();
  await act(async () => { allocated.resolve({ close, attach } as unknown as LocalStream); });
  expect(close).toHaveBeenCalledTimes(1); expect(attach).not.toHaveBeenCalled();
  expect(startLocal).not.toHaveBeenCalled(); expect(fixture.done).toHaveBeenCalledTimes(1);
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(done => { resolve = done; });
  return { promise, resolve };
}

function playerFixture(position = 0) {
  const capture = vi.fn(), close = vi.fn().mockResolvedValue(undefined), flush = vi.fn().mockResolvedValue(undefined);
  vi.mocked(PlayerPublisher).mockImplementation(function () { return { capture, close, flush } as unknown as PlayerPublisher; });
  vi.mocked(mediaUrl).mockResolvedValue("asset://synthetic");
  vi.mocked(prepareLocal).mockResolvedValue(false);
  vi.mocked(startLocal).mockResolvedValue({ session_id: "session", title: "Synthetic", position_ms: position });
  const done = vi.fn();
  const view = render(<LocalPlayer connection={{ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }}
    item={{ id: "asset", playable_id: "playable", title: "Synthetic", kind: "movie", position_ms: position, last_session_id: null, season_number: null, episode_number: null }} done={done} />);
  return { ...view, capture, close, flush, done };
}

it("cancels preparation before closing, without starting an actor when preparation resolves late", async () => {
  const prepared = deferred<boolean>();
  const fixture = playerFixture();
  expect(screen.getByRole("region", { name: "Player: Synthetic" })).toHaveFocus();
  vi.mocked(prepareLocal).mockReturnValue(prepared.promise);
  await act(async () => {});
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save & close player" })); });
  const signal = vi.mocked(prepareLocal).mock.calls[0][2];
  expect(signal.aborted).toBe(true);
  expect(fixture.done).not.toHaveBeenCalled();
  await act(async () => { prepared.resolve(false); });
  expect(startLocal).not.toHaveBeenCalled();
  expect(fixture.done).toHaveBeenCalledTimes(1);
});

it("waits for a pending startup and closes its exact session before reporting closed", async () => {
  const started = deferred<PlayerSession>();
  const fixture = playerFixture();
  vi.mocked(startLocal).mockReturnValue(started.promise);
  vi.mocked(closeLocal).mockResolvedValue(undefined);
  await act(async () => {});
  expect(startLocal).toHaveBeenCalledTimes(1);
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save & close player" })); });
  expect(fixture.done).not.toHaveBeenCalled();
  await act(async () => { started.resolve({ session_id: "late-session", title: "Synthetic", position_ms: 0 }); });
  expect(closeLocal).toHaveBeenCalledWith(expect.anything(), "late-session");
  expect(fixture.done).toHaveBeenCalledTimes(1);
  expect(fixture.capture).not.toHaveBeenCalled();
});

it("does not restart activation after unmount while the previous epoch is draining", async () => {
  const fixture = playerFixture();
  await act(async () => {});
  const video = fixture.container.querySelector("video")!;
  Object.defineProperties(video, { duration: { value: 60 }, currentTime: { value: 1, writable: true } });
  fireEvent.loadedMetadata(video);
  const drained = deferred<void>(); fixture.close.mockReturnValue(drained.promise);
  fireEvent.playing(video);
  fixture.unmount();
  await act(async () => { drained.resolve(); });
  expect(startLocal).toHaveBeenCalledTimes(1);
  expect(fixture.capture).toHaveBeenCalledTimes(1);
});

it("closes only the late activation session when its response arrives after unmount", async () => {
  const fixture = playerFixture();
  await act(async () => {});
  const video = fixture.container.querySelector("video")!;
  Object.defineProperties(video, { duration: { value: 60 }, currentTime: { value: 1, writable: true } });
  fireEvent.loadedMetadata(video);
  const activated = deferred<PlayerSession>();
  vi.mocked(startLocal).mockReturnValue(activated.promise);
  vi.mocked(closeLocal).mockResolvedValue(undefined);
  await act(async () => { fireEvent.playing(video); });
  expect(startLocal).toHaveBeenCalledTimes(2);
  fixture.unmount();
  await act(async () => { activated.resolve({ session_id: "late-activation", title: "Synthetic", position_ms: 1000 }); });
  expect(closeLocal).toHaveBeenCalledWith(expect.anything(), "late-activation");
  expect(fixture.capture).toHaveBeenCalledTimes(1);
});

it("retains the late session for exact cleanup retry if its close acknowledgement fails", async () => {
  const started = deferred<PlayerSession>();
  const fixture = playerFixture();
  vi.mocked(startLocal).mockReturnValue(started.promise);
  vi.mocked(closeLocal).mockRejectedValueOnce(new Error("lost close acknowledgement")).mockResolvedValue(undefined);
  await act(async () => {});
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save & close player" })); });
  await act(async () => { started.resolve({ session_id: "late-session", title: "Synthetic", position_ms: 0 }); });
  expect(fixture.done).not.toHaveBeenCalled();
  expect(screen.getByRole("status")).toHaveTextContent("could not be confirmed");
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Save & close player" })); });
  expect(closeLocal).toHaveBeenCalledTimes(2);
  expect(vi.mocked(closeLocal).mock.calls.map(call => call[1])).toEqual(["late-session", "late-session"]);
  expect(fixture.done).toHaveBeenCalledTimes(1);
});

it("retrying saving before metadata restore never enables an initial zero observation", async () => {
  const fixture = playerFixture(15000);
  await act(async () => {});
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Retry saving" })); });
  const video = fixture.container.querySelector("video")!;
  fireEvent.playing(video);
  await act(async () => {});
  expect(fixture.capture).not.toHaveBeenCalled();
  expect(startLocal).toHaveBeenCalledTimes(1);
});

it.each([60000, 61000])("preserves a saved offset of %i instead of emitting zero at a duration boundary", async position => {
  const fixture = playerFixture(position);
  await act(async () => {});
  const video = fixture.container.querySelector("video")!;
  Object.defineProperties(video, { duration: { value: 60 }, currentTime: { value: 0, writable: true } });
  fireEvent.loadedMetadata(video);
  expect(fixture.capture).not.toHaveBeenCalled();
  if (position === 60000) {
    expect(video.currentTime).toBe(60);
    fireEvent.seeked(video);
    expect(fixture.capture).toHaveBeenCalledWith(video, "seek");
  } else {
    expect(screen.getByRole("status")).toHaveTextContent("saved position");
    expect(video.currentTime).toBe(0);
  }
});

it("does not start a backend actor for cancelled StrictMode preparation", async () => {
  const close = vi.fn().mockResolvedValue(undefined);
  vi.mocked(PlayerPublisher).mockImplementation(function () { return { close } as unknown as PlayerPublisher; });
  vi.mocked(mediaUrl).mockResolvedValue("asset://synthetic");
  vi.mocked(prepareLocal).mockResolvedValue(false);
  vi.mocked(startLocal).mockResolvedValue({ session_id: "session", title: "Synthetic", position_ms: 0 });
  const { unmount } = render(<StrictMode><LocalPlayer connection={{ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }}
    item={{ id: "asset", playable_id: "playable", title: "Synthetic", kind: "movie", position_ms: 0, last_session_id: null, season_number: null, episode_number: null }} done={vi.fn()} /></StrictMode>);
  await act(async () => {});
  expect(startLocal).toHaveBeenCalledTimes(1);
  unmount();
});

it("does not send a heartbeat into an epoch being closed for activation", async () => {
  vi.useFakeTimers();
  let release!: () => void;
  const barrier = new Promise<void>(done => { release = done; });
  const capture = vi.fn(), close = vi.fn().mockReturnValueOnce(barrier).mockResolvedValue(undefined);
  vi.mocked(PlayerPublisher).mockImplementation(function () { return { capture, close } as unknown as PlayerPublisher; });
  vi.mocked(mediaUrl).mockResolvedValue("asset://synthetic");
  vi.mocked(prepareLocal).mockResolvedValue(false);
  vi.mocked(startLocal).mockResolvedValue({ session_id: "session", title: "Synthetic", position_ms: 0 });
  const { container, unmount } = render(<LocalPlayer connection={{ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }}
    item={{ id: "asset", playable_id: "playable", title: "Synthetic", kind: "movie", position_ms: 0, last_session_id: null, season_number: null, episode_number: null }} done={vi.fn()} />);
  await act(async () => {});
  const video = container.querySelector("video")!;
  Object.defineProperties(video, { paused: { value: false, configurable: true }, duration: { value: 60 }, currentTime: { value: 1, writable: true } });
  fireEvent.loadedMetadata(video);
  capture.mockClear();
  fireEvent.playing(video);
  // Buffer recovery can repeat playing while the epoch is draining.
  vi.mocked(video.pause).mockClear();
  fireEvent.playing(video);
  expect(video.pause).not.toHaveBeenCalled();
  await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
  expect(capture).not.toHaveBeenCalled();
  await act(async () => { release(); });
  expect(capture).toHaveBeenCalledWith(video, "play");
  expect(screen.getByRole("status")).toHaveTextContent("Playing in MediaMark");
  unmount();
});

it("switches episodes only after a confirmed save, retaining the current player on failure", async () => {
  const next = { id: "next", playable_id: "p2", title: "Next", kind: "episode", position_ms: 0, last_session_id: null, season_number: 1, episode_number: 2 };
  vi.mocked(episodeNeighbors).mockResolvedValue({ previous: null, next });
  const close = vi.fn().mockRejectedValueOnce(new Error("uncertain save")).mockResolvedValue(undefined);
  vi.mocked(PlayerPublisher).mockImplementation(function () { return { close, capture: vi.fn() } as unknown as PlayerPublisher; });
  vi.mocked(mediaUrl).mockResolvedValue("asset://synthetic"); vi.mocked(prepareLocal).mockResolvedValue(false);
  vi.mocked(startLocal).mockResolvedValue({ session_id: "s", title: "First", position_ms: 0 });
  const select = vi.fn();
  const { unmount } = render(<LocalPlayer connection={{ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }}
    item={{ ...next, id: "first", episode_number: 1 }} done={vi.fn()} onSelect={select} />);
  await act(async () => {});
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Next episode →" })); });
  expect(select).not.toHaveBeenCalled();
  expect(screen.getByText("Progress or player handoff could not be confirmed. Retry saving before closing.")).toBeInTheDocument();
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Next episode →" })); });
  expect(select).toHaveBeenCalledWith(next);
  unmount();
});
