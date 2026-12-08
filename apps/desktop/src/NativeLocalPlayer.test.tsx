import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { invoke } from "@tauri-apps/api/core";
import { LocalPlayerHost } from "./NativeLocalPlayer";
import { PlayerPublisher, startLocal } from "./localMedia";

vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => true, invoke: vi.fn() }));
vi.mock("./LocalPlayer", () => ({ LocalPlayer: () => <p>Compatibility fallback</p> }));
vi.mock("./localMedia", () => ({
  startLocal: vi.fn(), closeLocal: vi.fn(), localInVlc: vi.fn(), episodeNeighbors: vi.fn(),
  PlayerPublisher: vi.fn(),
}));

const props = {
  connection: { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) },
  item: { id: "local-asset", playable_id: "playable", title: "Synthetic", kind: "movie",
    position_ms: 12_000, last_session_id: null, season_number: null, episode_number: null },
};

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); vi.resetAllMocks(); });

it("falls back when the native runtime is unavailable", async () => {
  vi.mocked(invoke).mockResolvedValue(false);
  render(<LocalPlayerHost {...props} done={vi.fn()} />);
  expect(await screen.findByText("Compatibility fallback")).toBeVisible();
  expect(startLocal).not.toHaveBeenCalled();
});

it("restores the bookmark before recording and closes after saving", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  const capture = vi.fn(), close = vi.fn().mockResolvedValue(undefined), done = vi.fn();
  const order: string[] = [];
  vi.mocked(startLocal).mockResolvedValue({ session_id: "verified-session", position_ms: 12000, title: "Synthetic" });
  vi.mocked(PlayerPublisher).mockImplementation(function () {
    return { capture, close } as unknown as PlayerPublisher;
  });
  let state = 0, position = -1, frames = 0, pointerMoved = false;
  vi.mocked(invoke).mockImplementation(async (command, args) => {
    if (command === "native_player_available") return true;
    if (command === "native_pointer_activity") {
      const moved = pointerMoved;
      pointerMoved = false;
      return moved;
    }
    const action = (args as { action: { kind: string; asset?: string; position_ms?: number } }).action;
    if (action.kind === "open") expect(action).toEqual({ kind: "open", asset: props.item.id });
    if (action.kind === "play") { state = 3; position = 0; }
    if (action.kind === "seek") { position = action.position_ms!; order.push("seek"); }
    if (action.kind === "pause") { state = 4; order.push("pause"); }
    if (action.kind === "close") order.push("native close");
    return { state, position_ms: position, duration_ms: 60000, rate: 1, seekable: true,
      displayed_frames: ++frames, played_audio_buffers: frames };
  });
  capture.mockImplementation((_sample, kind) => {
    if (kind !== "heartbeat") order.push("capture");
  });
  close.mockImplementation(async () => { order.push("bookmark close"); });
  render(<LocalPlayerHost {...props} done={done} />);
  await screen.findByText("Ready. Press Play to resume.");
  fireEvent.click(screen.getByRole("button", { name: "Play" }));
  await screen.findByText("Playing the original file.");
  expect(order).toEqual(["seek", "capture"]);
  expect(capture).toHaveBeenCalledWith(expect.objectContaining({ currentTime: 12, paused: false }), "play");
  const clock = vi.spyOn(performance, "now").mockReturnValue(1000);
  fireEvent.click(screen.getByRole("button", { name: "Fullscreen" }));
  const exitFullscreen = await screen.findByRole("button", { name: "Exit fullscreen" });
  const dock = exitFullscreen.closest(".playback-dock");
  expect(invoke).toHaveBeenCalledWith("native_player", expect.objectContaining({
    action: { kind: "fullscreen", enabled: true },
  }));
  expect(dock).toHaveAttribute("data-visible", "true");
  clock.mockReturnValue(3700);
  await vi.waitFor(() => expect(dock).toHaveAttribute("inert"));
  pointerMoved = true;
  await vi.waitFor(() => expect(dock).not.toHaveAttribute("inert"));
  clock.mockReturnValue(6400);
  await vi.waitFor(() => expect(dock).toHaveAttribute("inert"));
  fireEvent.keyDown(screen.getByRole("region", { name: "Player: Synthetic" }), { key: "Tab" });
  await vi.waitFor(() => expect(screen.getByRole("button", { name: "Pause" })).toHaveFocus());
  // Disabled controls can return focus to the document during native operations.
  fireEvent.keyDown(document.body, { key: "Escape" });
  await screen.findByRole("button", { name: "Fullscreen" });
  expect(invoke).toHaveBeenCalledWith("native_player", expect.objectContaining({
    action: { kind: "fullscreen", enabled: false },
  }));
  expect(startLocal).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole("button", { name: "Save & close player" }));
  await vi.waitFor(() => expect(done).toHaveBeenCalledOnce());
  expect(order).toEqual(["seek", "capture", "pause", "capture", "bookmark close", "native close"]);
});

it("adds a subtitle from the player and switches the active track off and back on", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  let track = -1;
  let added = false;
  let playing = false;
  vi.mocked(startLocal).mockResolvedValue({ session_id: "subtitles-session", position_ms: 12_000, title: "Synthetic" });
  vi.mocked(PlayerPublisher).mockImplementation(function () {
    return { capture: vi.fn(), close: vi.fn().mockResolvedValue(undefined) } as unknown as PlayerPublisher;
  });
  vi.mocked(invoke).mockImplementation(async (name, args) => {
    if (name === "native_player_available") return true;
    const action = (args as { action: { kind: string; track?: number } }).action;
    if (action.kind === "add_subtitle") {
      if (!added) { added = true; track = 42; }
      else return null;
    }
    if (action.kind === "select_subtitle") track = action.track!;
    if (action.kind === "play") playing = true;
    return { state: playing ? 3 : 0, position_ms: playing ? 12_000 : -1, duration_ms: 60_000,
      seekable: true, rate: 1, subtitle_track: track,
      subtitle_tracks: added ? [{ id: 42, name: "English.srt" }] : [] };
  });
  render(<LocalPlayerHost {...props} done={vi.fn()} />);
  await screen.findByText("Ready. Press Play to resume.");
  const add = screen.getByRole("button", { name: "Add subtitles" });
  fireEvent.click(add);
  await screen.findByText("Subtitle file added. Press Play to see it.");
  expect(screen.getByText("0:12")).toBeVisible();
  expect(startLocal).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Play" }));
  const tracks = await screen.findByRole("combobox", { name: "Subtitle track" });
  expect(tracks).toHaveValue("42");
  fireEvent.change(tracks, { target: { value: "-1" } });
  await vi.waitFor(() => expect(tracks).toHaveValue("-1"));
  fireEvent.change(tracks, { target: { value: "42" } });
  await vi.waitFor(() => expect(tracks).toHaveValue("42"));
  fireEvent.click(add);
  await vi.waitFor(() => expect(add).toBeEnabled());
  expect(tracks).toHaveValue("42");
  expect(startLocal).toHaveBeenCalledOnce();
});
