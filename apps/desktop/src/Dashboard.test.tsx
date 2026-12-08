import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Dashboard, formatPosition } from "./Dashboard";
import { getMediaPage } from "./api";

vi.mock("./api", () => ({ getMediaPage: vi.fn() }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
const progress = { playable_id: "playable", device_id: "device", title: "Synthetic episode",
  identity_status: "provisional" as const, position_ms: 754000, completed: false };

beforeEach(() => { vi.useFakeTimers(); vi.mocked(getMediaPage).mockResolvedValue({ items: [], next_cursor: null }); });
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); });

it("does not fetch until a native connection is ready", () => {
  render(<Dashboard connection={null} />);
  expect(screen.getByText(/Remembered VLC tracking reconnects after you opt in/)).toBeInTheDocument();
  expect(getMediaPage).not.toHaveBeenCalled();
});

it("shows loading then truthful empty states", async () => {
  render(<Dashboard connection={connection} />);
  expect(screen.getByText("Loading saved progress…")).toBeInTheDocument();
  await act(async () => {});
  expect(screen.getByText("No saved progress yet.")).toBeInTheDocument();
  expect(screen.getByText("Nothing played yet.")).toBeInTheDocument();
});

it("renders persisted position, active time and provisional identity", async () => {
  vi.mocked(getMediaPage).mockImplementation(async (_conn, kind) => ({ items: [kind === "progress" ? progress : {
    ...progress, id: "session", source: "simulation", state: "stopped", active_time_ms: 4000,
  }], next_cursor: null }));
  render(<Dashboard connection={connection} />);
  await act(async () => {});
  expect(screen.getAllByText("12:34")).toHaveLength(2);
  expect(screen.getByText("Observed playing time: 0:04")).toBeInTheDocument();
  expect(screen.getByText("Unmatched · simulation · stopped")).toBeInTheDocument();
});

it("offers retry after failure and never displays private errors", async () => {
  vi.mocked(getMediaPage).mockRejectedValue(new Error("private path/token"));
  render(<Dashboard connection={connection} />);
  await act(async () => {});
  expect(screen.getAllByRole("alert")).toHaveLength(2);
  expect(screen.queryByText(/private path/)).not.toBeInTheDocument();
  vi.mocked(getMediaPage).mockResolvedValue({ items: [progress], next_cursor: null });
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Retry saved progress" })));
  expect(screen.getByText("12:34")).toBeInTheDocument();
});

it("paginates with accessible controls and cancels polling on unmount", async () => {
  vi.mocked(getMediaPage).mockImplementation(async (_conn, _kind, cursor) => ({ items: [], next_cursor: cursor ? null : "cursor" }));
  const view = render(<Dashboard connection={connection} />);
  await act(async () => {});
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Next page of recently played" })));
  expect(getMediaPage).toHaveBeenCalledWith(connection, "sessions", "cursor", expect.any(AbortSignal), "all");
  expect(screen.getByRole("button", { name: "First page of recently played" })).toBeInTheDocument();
  view.unmount();
  const count = vi.mocked(getMediaPage).mock.calls.length;
  await act(async () => vi.advanceTimersByTime(5000));
  expect(getMediaPage).toHaveBeenCalledTimes(count);
});

it("formats long/unknown offsets without conflating them with elapsed time", () => {
  expect(formatPosition(null)).toBe("Position unknown");
  expect(formatPosition(0)).toBe("0:00");
  expect(formatPosition(3723000)).toBe("1:02:03");
});

it("renders the observed filename and folder as plain text", async () => {
  vi.mocked(getMediaPage).mockResolvedValue({ items: [{ ...progress, file_path: "J:\\Synthetic Media\\Episode.mkv" }], next_cursor: null });
  render(<Dashboard connection={connection} />);
  await act(async () => {});
  expect(screen.getAllByText("File: Episode.mkv")).toHaveLength(2);
  expect(screen.getAllByText("Folder: J:\\Synthetic Media\\")).toHaveLength(2);
});

it("opens the latest observed session details without claiming playback control", async () => {
  vi.mocked(getMediaPage).mockImplementation(async (_conn, kind) => ({ items: kind === "sessions" ? [{ ...progress, id: "latest-session", state: "paused", active_time_ms: 4000 }] : [], next_cursor: null }));
  render(<Dashboard connection={connection} />);
  await act(async () => {});
  expect(screen.getByRole("heading", { name: "Synthetic episode", level: 2 })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "View session details" }));
  expect(screen.getByText("Playback state: paused")).toBeInTheDocument();
  expect(screen.getByText(/Playback commands run only when you choose Resume in VLC/)).toBeInTheDocument();
});

it("loads only the requested feed in dedicated history and progress views", async () => {
  const view = render(<Dashboard connection={connection} view="history" />);
  await act(async () => {});
  expect(getMediaPage).toHaveBeenCalledWith(connection, "sessions", null, expect.any(AbortSignal), "all");
  expect(getMediaPage).not.toHaveBeenCalledWith(connection, "progress", null, expect.any(AbortSignal));
  expect(screen.queryByRole("heading", { name: "Saved progress" })).not.toBeInTheDocument();
  view.unmount(); vi.mocked(getMediaPage).mockClear();
  render(<Dashboard connection={connection} view="progress" />);
  await act(async () => {});
  expect(getMediaPage).toHaveBeenCalledWith(connection, "progress", null, expect.any(AbortSignal));
  expect(getMediaPage).not.toHaveBeenCalledWith(connection, "sessions", null, expect.any(AbortSignal), "all");
});

it("does not invent a progress percentage without a known duration", async () => {
  vi.mocked(getMediaPage).mockResolvedValue({ items: [progress], next_cursor: null });
  render(<Dashboard connection={connection} view="progress" />);
  await act(async () => {});
  expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
});
