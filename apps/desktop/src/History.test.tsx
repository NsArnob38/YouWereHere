import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { getMediaPage, type MediaRow } from "./api";
import { History } from "./History";
import { historyGroups, mergeHistory } from "./historyGroups";
import { localFromHistory } from "./localMedia";

vi.mock("./api", async original => ({ ...await original<typeof import("./api")>(), getMediaPage: vi.fn() }));
vi.mock("./localMedia", () => ({ localFromHistory: vi.fn() }));
afterEach(() => vi.resetAllMocks());

const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
function session(id: string, day: number, extra: Partial<MediaRow> = {}): MediaRow {
  return {
    id, playable_id: id, device_id: "desktop", title: id, identity_status: "provisional",
    position_ms: 1000, completed: false, state: "paused", active_time_ms: 0,
    started_at: new Date(2026, 11, day, 12).toISOString(), ...extra,
  };
}

it("groups by local date with newest sessions first and keeps unknown dates visible", () => {
  const groups = historyGroups([
    session("older", 6),
    session("undated", 7, { started_at: null }),
    session("same day", 8, { first_ingest_ordinal: 1 }),
    session("latest", 8, { first_ingest_ordinal: 2 }),
  ], "all");
  expect(groups.map(group => group.rows.map(row => row.id))).toEqual([
    ["latest", "same day"], ["older"], ["undated"],
  ]);
  expect(groups[2].title).toBe("Date unavailable");
});

it("keeps folder origins distinct and uses canonical or explicit seasons in numeric order", () => {
  const groups = historyGroups([
    session("later season", 8, { file_path: "D:\\Shows\\Example\\Season 10\\Episode 3.mkv" }),
    session("unrelated", 6, { file_path: "D:\\Archive\\Example\\Movie.mkv" }),
    session("earlier season", 7, { file_path: "d:/shows/Example/Season 2/Example.S02E01.mkv" }),
    session("canonical", 6, { file_path: "D:\\Shows\\Example\\Misleading.S09E01.mkv",
      playable_kind: "episode", series_id: "catalog-series", series_title: "Example", season_number: 0 }),
    session("no path", 5),
  ], "local");
  expect(groups.map(group => group.title)).toEqual(["Example", "Example", "Folder unavailable"]);
  expect(groups[0].children?.map(group => group.title)).toEqual(["Season 0", "Season 2", "Season 10"]);
  expect(groups[1].rows.map(row => row.id)).toEqual(["unrelated"]);
  expect(groups[2].rows.map(row => row.id)).toEqual(["no path"]);
});

it("filters sources and expands seasons that arrive on an older page", async () => {
  const ten = session("Episode from season ten", 8, { source: "vlc", file_path: "D:\\Shows\\Example\\Season 10\\Episode.mkv" });
  const two = session("Episode from season two", 7, { source: "mediamark", file_path: "D:\\Shows\\Example\\Season 2\\Episode.mkv" });
  const youtube = session("YouTube clip", 8, { source: "youtube" });
  vi.mocked(getMediaPage).mockImplementation(async (_connection, _kind, cursor, _signal, source) => {
    if (source === "youtube") return { items: [youtube], next_cursor: null };
    if (source === "local") return cursor
      ? { items: [two], next_cursor: null }
      : { items: [ten], next_cursor: "older-local" };
    return { items: [youtube, ten], next_cursor: null };
  });
  render(<History connection={connection} />);
  expect(await screen.findByRole("heading", { name: "YouTube clip" })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "YouTube" }));
  expect(await screen.findByRole("heading", { name: "YouTube clip" })).toBeVisible();
  expect(screen.queryByRole("heading", { name: ten.title })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Local files" }));
  fireEvent.click(await screen.findByRole("button", { name: /^Season 10/ }));
  expect(screen.getByRole("heading", { name: ten.title })).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Load older activity" }));
  const seasonTwo = await screen.findByRole("button", { name: /^Season 2/ });
  const seasonTen = screen.getByRole("button", { name: /^Season 10/ });
  expect(seasonTwo.compareDocumentPosition(seasonTen) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.queryByRole("heading", { name: two.title })).not.toBeInTheDocument();
  fireEvent.click(seasonTwo);
  expect(screen.getByRole("heading", { name: two.title })).toBeVisible();
  expect(screen.getByRole("heading", { name: ten.title })).toBeVisible();
});

it("groups anime by show across pages and dates while keeping separate episode bookmarks", async () => {
  const animepahe = session("Watch Copper Moon Episode 1030 English Subbed | Animepahe", 18, {
    source: "anime_browser", episode_site: "animepahe.ch", position_ms: 125_000,
  });
  const latest = session("Copper Moon Episode 1024 English subbed - FixtureTV", 17, {
    source: "anime_browser", position_ms: 708_000, episode_cover_id: "copper-moon-cover",
  });
  const older = session("COPPER MOON Episode 1021 English subbed - FixtureTV", 16, {
    source: "anime_browser", position_ms: 401_000,
  });
  const seasonTen = session("Skybound Harbor S10E02", 17, { source: "anime_browser" });
  const seasonTwo = session("Skybound Harbor Season 2 Episode 11 English Subbed - FixtureTV", 17, {
    source: "anime_browser",
  });
  vi.mocked(getMediaPage).mockImplementation(async (_connection, _kind, cursor, _signal, source) =>
    source !== "anime" ? { items: [], next_cursor: null } : cursor
      ? { items: [older], next_cursor: null }
      : { items: [animepahe, latest, seasonTen, seasonTwo], next_cursor: "older-anime" });
  render(<History connection={connection} />);
  fireEvent.click(screen.getByRole("button", { name: "Anime websites" }));
  fireEvent.click(await screen.findByRole("button", { name: /^Copper Moon /i }));
  expect(screen.queryByRole("button", { name: /^Watch Copper Moon /i })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /^Episodes / }));
  expect(screen.getByRole("heading", { name: "Episode 1024" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Episode 1030" })).toBeVisible();
  expect(screen.getByText("2:05")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Load older activity" }));
  const earlier = await screen.findByRole("heading", { name: "Episode 1021" });
  expect(screen.getAllByRole("button", { name: /^Copper Moon /i })).toHaveLength(1);
  expect(earlier.compareDocumentPosition(screen.getByRole("heading", { name: "Episode 1024" }))
    & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByText("11:48")).toBeVisible();
  expect(screen.getByText("6:41")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: /^Skybound Harbor / }));
  const two = screen.getByRole("button", { name: /^Season 2 / });
  const ten = screen.getByRole("button", { name: /^Season 10 / });
  expect(two.compareDocumentPosition(ten) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  fireEvent.click(two);
  expect(screen.getByRole("heading", { name: "Episode 11" })).toBeVisible();
});

it("preserves Watch in titles without the Animepahe page wrapper and in confirmed titles", () => {
  const groups = historyGroups([
    session("Watch This Show Episode 1 | Animepahe", 17, { episode_site: "other.example" }),
    session("Watch This Show Episode 2", 17, { episode_site: "animepahe.ch" }),
    session("Watch This Show Episode 3 | Animepahe", 17, {
      episode_site: "animepahe.ch", series_id: "confirmed-series", series_title: "Watch This Show",
      playable_kind: "episode", season_number: 1, episode_number: 3,
    }),
  ], "anime");
  expect(groups.map(group => group.title)).toEqual(["Watch This Show"]);
  expect(groups[0].children?.map(group => group.rows.length)).toEqual([1, 2]);
});

it("shows one current bookmark and opens the existing player", async () => {
  const row = session("Recorded movie", 8, {
    source: "vlc", position_ms: 11000, history_key: "file:desktop:fixture", file_path: "D:\\Movies\\Fixture.mp4",
  });
  const item = {
    id: "local-asset", playable_id: row.playable_id, title: row.title, kind: "movie",
    position_ms: 11000, last_session_id: "rewatch", season_number: null, episode_number: null,
  };
  vi.mocked(getMediaPage).mockResolvedValue({ items: [row], next_cursor: null });
  vi.mocked(localFromHistory).mockResolvedValue(item);
  const play = vi.fn();
  render(<History connection={connection} onPlay={play} />);
  expect(await screen.findByText("0:11")).toBeVisible();
  expect(screen.queryByText("1:25")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Play Recorded movie in MediaMark" }));
  await waitFor(() => expect(play).toHaveBeenCalledWith(item));
  expect(localFromHistory).toHaveBeenCalledWith(connection, row.id, expect.any(AbortSignal));
});

it("refreshes older loaded cards from a rewatch without merging different files", () => {
  const previous = session("old", 6, { file_path: "D:\\Movies\\Example.mkv", position_ms: 85000, history_key: "file:desktop:fixture" });
  const other = session("different", 7, { file_path: "D:\\Backup\\Example.mkv", position_ms: 70000, history_key: "file:desktop:backup" });
  const rewatch = session("new", 8, { file_path: "d:/movies/Example.mkv", position_ms: 11000, history_key: "file:desktop:fixture" });
  expect(mergeHistory([previous, other], [rewatch])).toEqual([rewatch, other]);
});
