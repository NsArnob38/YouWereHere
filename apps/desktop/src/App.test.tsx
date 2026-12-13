import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { invoke } from "@tauri-apps/api/core";
import { App } from "./App";
import { Dashboard } from "./Dashboard";

vi.mock("./LocalServiceStatus", () => ({ LocalServiceStatus: () => <span>Service preview</span> }));
vi.mock("@tauri-apps/api/core", async importOriginal => ({
  ...await importOriginal<typeof import("@tauri-apps/api/core")>(), invoke: vi.fn(),
}));
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it("provides real navigation with an active page and truthful unavailable state", () => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  render(<App />);
  expect(screen.getByRole("heading", { name: /Make yourself\s*at home/ })).toBeVisible();
  expect(screen.queryByRole("navigation", { name: "Main navigation" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Continue as guest" }));
  expect(screen.getByRole("button", { name: "Home" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByRole("button", { name: "History" }));
  expect(screen.getByRole("heading", { name: "Playback history" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Playback history" })).toHaveFocus();
  expect(screen.getByRole("button", { name: "History" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByRole("button", { name: "Library" }));
  expect(screen.getByRole("heading", { name: "Your space is getting ready" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Your space is getting ready" })).toHaveFocus();
  expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main-content");
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0);
  fireEvent.click(screen.getByRole("button", { name: "Open profile" }));
  expect(screen.getByRole("heading", { name: "Taste Wall." })).toHaveFocus();
  fireEvent.click(screen.getByRole("button", { name: "Manage account" }));
  expect(screen.getByRole("heading", { name: /Make yourself\s*at home/ })).toHaveFocus();
});

it("shows YouTube titles and bookmarks without local-file details", async () => {
  vi.mocked(invoke).mockResolvedValue(undefined);
  const row = {
    device_id: "device", identity_status: "provisional", position_ms: 198000,
    completed: false, state: "paused", active_time_ms: 2000, source: "youtube", file_path: null,
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async () => Response.json({
    next_cursor: null, items: [
      { ...row, id: "named", playable_id: "one", title: "Recorded YouTube title" },
      { ...row, id: "legacy", playable_id: "two", title: "Unmatched media", youtube_video_id: "Fixture0001" },
    ],
  }));
  render(<Dashboard view="history" connection={{ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }} />);
  expect(await screen.findByRole("heading", { name: "Recorded YouTube title" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "YouTube video" })).toBeVisible();
  expect(screen.getAllByText("3:18")).toHaveLength(2);
  expect(screen.queryByText("No file path recorded")).toBeNull();
  expect(screen.queryByRole("button", { name: "Resume in VLC" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Resume Unmatched media on YouTube" }));
  expect(await screen.findByText("Opened YouTube at the saved timestamp.")).toBeVisible();
  expect(invoke).toHaveBeenCalledWith("open_youtube_bookmark", { videoId: "Fixture0001", positionMs: 198000 });
});

it("renders the saved YouTube thumbnail through the local API", async () => {
  const createUrl = vi.fn(() => "blob:mediamark-thumbnail");
  const revokeUrl = vi.fn();
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = createUrl;
    static revokeObjectURL = revokeUrl;
  });
  const base = "http://127.0.0.1:43123";
  const path = `${base}/api/v1/youtube/thumbnails/Fixture0001`;
  const token = "a".repeat(64);
  const localFetch = vi.spyOn(globalThis, "fetch").mockImplementation(async input => {
    if (input === path) return new Response("fixture JPEG", { headers: { "Content-Type": "image/jpeg" } });
    return Response.json({ next_cursor: null, items: [{
      playable_id: "one", device_id: "device", identity_status: "provisional", position_ms: 1000,
      completed: false, source: "youtube", title: "Saved video", youtube_video_id: "Fixture0001",
    }] });
  });
  const view = render(<Dashboard view="progress" connection={{ base_url: base, token }} />);
  await screen.findByRole("heading", { name: "Saved video" });
  await waitFor(() => expect(view.container.querySelector(".youtube-thumbnail img"))
    .toHaveAttribute("src", "blob:mediamark-thumbnail"));
  expect(localFetch).toHaveBeenCalledWith(path, expect.objectContaining({
    headers: { Authorization: `Bearer ${token}` }, credentials: "omit",
  }));
  view.unmount();
  expect(revokeUrl).toHaveBeenCalledWith("blob:mediamark-thumbnail");
});
