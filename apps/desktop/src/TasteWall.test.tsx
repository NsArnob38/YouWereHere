import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { TasteWall } from "./TasteWall";
import { getMediaPage, type MediaRow } from "./api";

vi.mock("./api", () => ({ getMediaPage: vi.fn() }));

it("groups watched episodes, channels and reported video types without linking to media", async () => {
  const row: MediaRow = {
    device_id: "device", playable_id: "episode-1", position_ms: 2500, completed: false,
    identity_status: "confirmed", title: "Fixture", source: "vlc",
  };
  vi.mocked(getMediaPage).mockImplementation(async (_connection, _kind, _cursor, _signal, source) => {
    const episode = { ...row, series_title: "Fixture Show", series_id: "series", playable_kind: "episode" };
    const video = { ...row, source: "youtube", youtube_channel: "@Fixture", youtube_category: "Science & Technology" };
    return {
      items: source === "local"
        ? [episode, { ...episode, playable_id: "episode-2" }, { ...row, title: "Unplayed video", position_ms: 0 }]
        : [video, { ...video, playable_id: "video-2", youtube_channel: "@fixture" }, { ...row, source: "youtube" }],
      next_cursor: "more",
    };
  });
  const view = render(<TasteWall connection={{ base_url: "http://127.0.0.1:1420", token: "a".repeat(64) }}
    playerActive={false} manageAccount={vi.fn()} />);
  expect(await screen.findByRole("heading", { name: "Fixture Show" })).toBeVisible();
  expect(screen.getByText("2 episodes")).toBeVisible();
  expect(screen.getByRole("heading", { name: "@Fixture" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "@Fixture" }).parentElement).toHaveTextContent("2 videos");
  expect(screen.getByRole("tab", { name: "YouTube categories" })).toHaveAttribute("aria-selected", "false");
  expect(screen.getByText("Based on up to 50 recent items per source.")).toBeVisible();
  expect(within(view.container).queryAllByRole("link")).toHaveLength(0);
  expect(screen.getAllByRole("button")).toHaveLength(1);
});

it("shows only the three channels with the most distinct recent videos, using recency for ties", async () => {
  const channels = ["@Recent", "@Dropped", "@RunnerUp", "@Leader", "@Leader", "@RunnerUp", "@Leader"];
  vi.mocked(getMediaPage).mockImplementation(async (_connection, _kind, _cursor, _signal, source) => ({
    items: source === "youtube" ? channels.map((channel, index): MediaRow => ({
      device_id: "device", playable_id: String(index), title: "Video " + index,
      source: "youtube", youtube_channel: channel, position_ms: 2000,
      identity_status: "confirmed", completed: false,
    })) : [],
    next_cursor: null,
  }));
  render(<TasteWall connection={{ base_url: "http://127.0.0.1:1420", token: "a".repeat(64) }}
    playerActive={false} manageAccount={vi.fn()} />);
  const shelf = (await screen.findByRole("heading", { name: "Top YouTube channels" })).closest("section")!;
  expect(within(shelf).getAllByRole("heading", { level: 3 }).map(node => node.textContent))
    .toEqual(["@Leader", "@RunnerUp", "@Recent"]);
});
