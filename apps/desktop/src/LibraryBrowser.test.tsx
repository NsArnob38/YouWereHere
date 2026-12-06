import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { LibraryBrowser } from "./LibraryBrowser";
import { libraryGroups, groupEpisodes } from "./localMedia";
vi.mock("./localMedia", () => ({ libraryGroups: vi.fn(), groupEpisodes: vi.fn(), localInVlc: vi.fn() }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
beforeEach(() => {
  vi.mocked(libraryGroups).mockResolvedValue({ items: [{ id: "show", title: "Synthetic show", kind: "series", playable_count: 3 }], next_cursor: null });
  vi.mocked(groupEpisodes).mockResolvedValue({ items: [{ id: "episode", playable_id: "p", title: "Synthetic E02", kind: "episode", season_number: 1, episode_number: 2, position_ms: 12000, last_session_id: "s" }], seasons: [1, 2], next_cursor: "next-page" });
});
afterEach(() => vi.resetAllMocks());

it("shows a single show card and loads its season list only when opened", async () => {
  const play = vi.fn();
  render(<LibraryBrowser connection={connection} revision={0} onPlay={play} playerActive={false} />);
  expect(await screen.findByRole("button", { name: "Open Synthetic show" })).toBeInTheDocument();
  expect(screen.queryByText("Synthetic E02")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Open Synthetic show" }));
  await screen.findByText("Synthetic E02");
  expect(screen.getByText("Saved at 0:12")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Season", { exact: true }), { target: { value: "2" } });
  await waitFor(() => expect(groupEpisodes).toHaveBeenLastCalledWith(connection, "show", "2", null, expect.any(AbortSignal)));
  fireEvent.click(await screen.findByRole("button", { name: "Play here" }));
  expect(play).toHaveBeenCalledWith(expect.objectContaining({ id: "episode" }));
});

it("searches server-side and blocks opening another file while playback is active", async () => {
  render(<LibraryBrowser connection={connection} revision={0} onPlay={vi.fn()} playerActive />);
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Synthetic" } });
  await waitFor(() => expect(libraryGroups).toHaveBeenLastCalledWith(connection, "Synthetic", "", null, expect.any(AbortSignal)));
  fireEvent.click(await screen.findByRole("button", { name: "Open Synthetic show" }));
  expect(await screen.findByRole("button", { name: "Play here" })).toBeDisabled();
});

it("moves focus into show details and returns it to search without stealing later focus", async () => {
  render(<LibraryBrowser connection={connection} revision={0} onPlay={vi.fn()} playerActive={false} />);
  const card = await screen.findByRole("button", { name: "Open Synthetic show" });
  card.focus(); fireEvent.click(card);
  expect(screen.getByRole("heading", { name: "Synthetic show" })).toHaveFocus();
  fireEvent.click(screen.getByRole("button", { name: /All shows & movies/ }));
  expect(screen.getByRole("searchbox")).toHaveFocus();
  const filter = screen.getByLabelText("Show", { exact: true }); filter.focus();
  await screen.findByRole("button", { name: "Open Synthetic show" });
  expect(filter).toHaveFocus();
});

it("handles a new app search request from details and ignores stale request tokens", async () => {
  const props = { connection, revision: 0, onPlay: vi.fn(), playerActive: false };
  const view = render(<LibraryBrowser {...props} searchRequest={1} />);
  expect(screen.getByRole("searchbox")).toHaveFocus();
  fireEvent.click(await screen.findByRole("button", { name: "Open Synthetic show" }));
  view.rerender(<LibraryBrowser {...props} searchRequest={1} revision={1} />);
  expect(screen.getByRole("heading", { name: "Synthetic show" })).toHaveFocus();
  view.rerender(<LibraryBrowser {...props} searchRequest={2} />);
  expect(screen.getByRole("searchbox")).toHaveFocus();
});
