import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Library } from "./Library";
vi.mock("./LocalFiles", () => ({ LocalFiles: () => null }));
import { getCatalog, saveCatalog, confirmMatch } from "./api";

vi.mock("./api", () => ({ getCatalog: vi.fn(), saveCatalog: vi.fn(), confirmMatch: vi.fn() }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
beforeEach(() => { vi.mocked(getCatalog).mockResolvedValue({ items: [], next_cursor: null }); });
afterEach(() => vi.resetAllMocks());

it("shows truthful empty catalog and saves an offline title", async () => {
  render(<Library connection={connection} />);
  fireEvent.click(screen.getByText("Manage catalog and source matches"));
  expect(await screen.findAllByText("No items found.")).toHaveLength(3);
  fireEvent.change(screen.getByLabelText("Title name"), { target: { value: "Synthetic title" } });
  fireEvent.click(screen.getByRole("button", { name: "Add title" }));
  await waitFor(() => expect(saveCatalog).toHaveBeenCalledWith(connection, "media-items",
    { kind: "series", canonical_title: "Synthetic title", release_year: null }, undefined));
  expect(await screen.findByText("Saved locally.")).toBeInTheDocument();
});

it("shows a sanitized failure without pretending the title was saved", async () => {
  vi.mocked(saveCatalog).mockRejectedValue(new Error("private-path"));
  render(<Library connection={connection} />);
  fireEvent.click(screen.getByText("Manage catalog and source matches"));
  fireEvent.change(screen.getByLabelText("Title name"), { target: { value: "Synthetic title" } });
  fireEvent.click(screen.getByRole("button", { name: "Add title" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not save");
  expect(screen.queryByText("Saved locally.")).not.toBeInTheDocument();
  expect(screen.queryByText(/private-path/)).not.toBeInTheDocument();
});

it("confirms a source using the observed revision", async () => {
  const source = { id: "source", title: "Unmatched media", revision: 3 };
  vi.mocked(getCatalog).mockImplementation(async (_connection, kind) => ({ items:
    kind === "source-assets" ? [source] : kind === "playable-items" ? [{ id: "episode", display_title: "Episode 1" }] : [], next_cursor: null }));
  render(<Library connection={connection} />);
  fireEvent.click(screen.getByText("Manage catalog and source matches"));
  const selector = await screen.findByLabelText("Match Unmatched media to");
  fireEvent.change(selector, { target: { value: "episode" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm match" }));
  await waitFor(() => expect(confirmMatch).toHaveBeenCalledWith(connection, source, "episode"));
});

it("keeps edit controls accessible and submits the existing identity", async () => {
  vi.mocked(getCatalog).mockImplementation(async (_connection, kind) => ({ items:
    kind === "media-items" ? [{ id: "series", kind: "series", canonical_title: "Old title" }] : [], next_cursor: null }));
  render(<Library connection={connection} />);
  fireEvent.click(screen.getByText("Manage catalog and source matches"));
  fireEvent.click(await screen.findByRole("button", { name: "Edit Old title" }));
  fireEvent.change(screen.getByLabelText("Title name"), { target: { value: "New title" } });
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
  await waitFor(() => expect(saveCatalog).toHaveBeenCalledWith(connection, "media-items",
    { kind: "series", canonical_title: "New title", release_year: null }, "series"));
});
