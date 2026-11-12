import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { LocalApiError, resumeSession } from "./api";
import { ResumeButton } from "./ResumeButton";

vi.mock("./api", async original => ({ ...await original<typeof import("./api")>(), resumeSession: vi.fn() }));
afterEach(() => vi.resetAllMocks());
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
const row = { playable_id: "item", device_id: "device", last_session_id: "session", title: "Synthetic",
  identity_status: "provisional" as const, position_ms: 23000, file_path: "J:\\Synthetic\\test.wav", completed: false };

it("requires an explicit click and sends only the saved session ID", async () => {
  vi.mocked(resumeSession).mockResolvedValue(23000);
  render(<ResumeButton row={row} connection={connection} />);
  expect(resumeSession).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Resume Synthetic in VLC" }));
  await waitFor(() => expect(resumeSession).toHaveBeenCalledWith(connection, "session"));
  expect(await screen.findByRole("status")).toHaveTextContent("Verified position: 0:23");
});

it("shows safe missing-file guidance and never private backend details", async () => {
  vi.mocked(resumeSession).mockRejectedValue(new LocalApiError("resume_file_missing"));
  render(<ResumeButton row={row} connection={connection} />);
  fireEvent.click(screen.getByRole("button"));
  expect(await screen.findByRole("alert")).toHaveTextContent("moved or deleted");
  expect(screen.queryByText(/J:/)).not.toBeInTheDocument();
});

it("does not offer control without a saved position or file", () => {
  const view = render(<ResumeButton row={{ ...row, position_ms: null }} connection={connection} />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  view.rerender(<ResumeButton row={{ ...row, file_path: null }} connection={connection} />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("prevents repeat clicks while the first request is pending", async () => {
  let finish!: (position: number) => void;
  vi.mocked(resumeSession).mockImplementation(() => new Promise(resolve => { finish = resolve; }));
  render(<ResumeButton row={row} connection={connection} />);
  fireEvent.click(screen.getByRole("button"));
  expect(screen.getByRole("button")).toBeDisabled();
  fireEvent.click(screen.getByRole("button"));
  expect(resumeSession).toHaveBeenCalledTimes(1);
  finish(23000);
  await screen.findByRole("status");
});
