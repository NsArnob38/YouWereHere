import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { LocalFiles } from "./LocalFiles";
import * as media from "./localMedia";
import { suggestFilename } from "./filenameParser";

vi.mock("./localMedia", async original => ({ ...await original<typeof import("./localMedia")>(),
  chooseFolder: vi.fn(), listLocal: vi.fn(), importLocal: vi.fn() }));
vi.mock("./LibraryBrowser", () => ({ LibraryBrowser: () => null }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
afterEach(() => vi.resetAllMocks());

it("retains only unacknowledged folder chunks and makes partial success visible", async () => {
  vi.mocked(media.listLocal).mockResolvedValue({ items: [], next_cursor: null });
  vi.mocked(media.chooseFolder).mockResolvedValue({ entries: [suggestFilename("C:\\Show S01E02.mkv"), suggestFilename("C:\\Show S02E01.mkv")], skipped: 2, truncated: true });
  vi.mocked(media.importLocal).mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("private-path"));
  render(<LocalFiles connection={connection} parents={[]} onPlay={vi.fn()} playerActive={false} />);
  fireEvent.click(screen.getByRole("button", { name: "Add folder" }));
  await screen.findByDisplayValue("Show — S01E02");
  expect(screen.getByText(/Folder limit reached/)).toHaveTextContent("2 inaccessible or linked entries skipped");
  fireEvent.click(screen.getByRole("button", { name: "Add selected files" }));
  await screen.findByText(/1 files added. Remaining files are still in review/);
  expect(screen.queryByDisplayValue("Show — S01E02")).not.toBeInTheDocument();
  expect(screen.getByDisplayValue("Show — S02E01")).toBeInTheDocument();
  expect(screen.queryByText(/private-path/)).not.toBeInTheDocument();
  vi.mocked(media.importLocal).mockResolvedValue(undefined);
  fireEvent.click(screen.getByRole("button", { name: "Add selected files" }));
  await waitFor(() => expect(media.importLocal).toHaveBeenCalledTimes(3));
  expect(vi.mocked(media.importLocal).mock.calls[2][1]).toMatchObject({ season: 2 });
  await screen.findByText("Files added locally. Existing manual matches were kept.");
});
