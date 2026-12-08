import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Connections } from "./Connections";
import { apiGet, disableVlc, enableVlc, getVlcStatus, setupAutomaticVlc, startAutomaticVlc, forgetAutomaticVlc, type VlcStatus } from "./api";

vi.mock("./api", async importOriginal => ({ ...await importOriginal<typeof import("./api")>(),
  disableVlc: vi.fn(), enableVlc: vi.fn(), getVlcStatus: vi.fn(), setupAutomaticVlc: vi.fn(),
  startAutomaticVlc: vi.fn(), forgetAutomaticVlc: vi.fn(), apiGet: vi.fn() }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
const disabled: VlcStatus = { enabled: false, state: "disabled", error_code: null, port: 8080,
  last_observed_at: null, last_playback_state: null };
beforeEach(() => {
  vi.mocked(getVlcStatus).mockResolvedValue(disabled);
  vi.mocked(apiGet).mockResolvedValue({ extension_id: null });
});
afterEach(() => vi.resetAllMocks());

it("remembers a YouTube extension without displaying a pairing code", async () => {
  const id = "a".repeat(32);
  vi.mocked(apiGet).mockImplementation(async (_connection, path) =>
    path.endsWith("/remember") ? { status: "approved" } : { extension_id: null });
  render(<Connections connection={connection} />);
  fireEvent.change(await screen.findByLabelText("Chrome extension ID"), { target: { value: id } });
  fireEvent.click(screen.getByRole("button", { name: "Approve YouTube extension" }));
  expect(await screen.findByText("Extension approved.")).toBeVisible();
  expect(apiGet).toHaveBeenCalledWith(connection, "/api/v1/connectors/youtube/remember",
    expect.any(AbortSignal), "POST", { extension_id: id });
  fireEvent.click(screen.getByRole("button", { name: "Disconnect YouTube extension" }));
  expect(await screen.findByText("YouTube extension disconnected.")).toBeVisible();
  expect(screen.queryByLabelText("Pairing code")).toBeNull();
});

it("restores access to the bundled extension without an ID after disconnect", async () => {
  const id = "a".repeat(32);
  let connected = true;
  vi.mocked(apiGet).mockImplementation(async (_connection, path) => {
    if (path.endsWith("/disconnect")) connected = false;
    if (path.endsWith("/connect")) connected = true;
    return { extension_id: connected ? id : null, connected, bundled: true };
  });
  render(<Connections connection={connection} />);
  const disconnect = await screen.findByRole("button", { name: "Disconnect YouTube extension" });
  expect(screen.queryByLabelText("Chrome extension ID")).toBeNull();
  fireEvent.click(disconnect);
  fireEvent.click(await screen.findByRole("button", { name: "Allow Chrome connection" }));
  expect(await screen.findByRole("button", { name: "Disconnect YouTube extension" })).toBeVisible();
  expect(apiGet).toHaveBeenCalledWith(connection, "/api/v1/connectors/youtube/connect",
    expect.any(AbortSignal), "POST");
});

it("is disabled until the user submits and clears the password immediately", async () => {
  render(<Connections connection={connection} />);
  expect(await screen.findByText("VLC: disabled")).toBeInTheDocument();
  expect(enableVlc).not.toHaveBeenCalled();
  const password = screen.getByLabelText("VLC HTTP password");
  fireEvent.change(password, { target: { value: "synthetic-only" } });
  fireEvent.click(screen.getByRole("button", { name: "Connect VLC" }));
  expect(password).toHaveValue("");
  await waitFor(() => expect(enableVlc).toHaveBeenCalledWith(connection, 8080, "synthetic-only"));
});

it("reports authentication failure without rendering private error text", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, state: "failed", error_code: "authentication_failed" });
  render(<Connections connection={connection} />);
  expect(await screen.findByText(/VLC rejected the password/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Connect VLC" })).toBeInTheDocument();
});

it("lets the user disable an active connection", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, enabled: true, state: "connected", last_playback_state: "playing" });
  render(<Connections connection={connection} />);
  expect(await screen.findByText("VLC: connected · playing")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Disconnect VLC" }));
  await waitFor(() => expect(disableVlc).toHaveBeenCalledWith(connection));
});

it("clears the password on a failed submission and offers useful retry guidance", async () => {
  vi.mocked(enableVlc).mockRejectedValue(new Error("private-secret-and-path"));
  render(<Connections connection={connection} />);
  await screen.findByText("VLC: disabled");
  fireEvent.change(screen.getByLabelText("VLC HTTP password"), { target: { value: "synthetic-only" } });
  fireEvent.click(screen.getByRole("button", { name: "Connect VLC" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Could not start");
  expect(screen.getByLabelText("VLC HTTP password")).toHaveValue("");
  expect(screen.getByLabelText("VLC HTTP password")).toHaveFocus();
  expect(screen.queryByText(/private-secret/)).not.toBeInTheDocument();
});

it("does not render untrusted backend diagnostic details", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, state: "failed", error_code: "synthetic-private-detail" });
  render(<Connections connection={connection} />);
  expect(await screen.findByText(/Check VLC and reconnect/)).toBeInTheDocument();
  expect(screen.queryByText(/synthetic-private-detail/)).not.toBeInTheDocument();
});

it("stops observation-status polling when unmounted", async () => {
  const view = render(<Connections connection={connection} />);
  await screen.findByText("VLC: disabled");
  view.unmount();
  vi.useFakeTimers();
  const count = vi.mocked(getVlcStatus).mock.calls.length;
  await act(async () => vi.advanceTimersByTime(5000));
  expect(getVlcStatus).toHaveBeenCalledTimes(count);
  vi.useRealTimers();
});

it("explains one-time changes and clears the setup secret before submitting", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, automatic_enabled: false, credential_saved: false });
  render(<Connections connection={connection} />);
  await screen.findByText(/One-time setup: close VLC first/);
  const password = screen.getByLabelText("VLC HTTP password");
  fireEvent.change(password, { target: { value: "synthetic-only" } });
  fireEvent.click(screen.getByRole("button", { name: "Set up automatic tracking" }));
  expect(password).toHaveValue("");
  await waitFor(() => expect(setupAutomaticVlc).toHaveBeenCalledWith(connection, 8080, "synthetic-only"));
  expect(enableVlc).not.toHaveBeenCalled();
});

it("enables a saved connection without asking for its password and can forget it", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, automatic_enabled: false, credential_saved: true });
  render(<Connections connection={connection} />);
  fireEvent.click(await screen.findByRole("button", { name: "Enable automatic tracking" }));
  await waitFor(() => expect(startAutomaticVlc).toHaveBeenCalledWith(connection));
  await waitFor(() => expect(screen.getByRole("button", { name: "Forget saved connection" })).not.toBeDisabled());
  fireEvent.click(screen.getByRole("button", { name: "Forget saved connection" }));
  await waitFor(() => expect(forgetAutomaticVlc).toHaveBeenCalledWith(connection));
  expect(await screen.findByText("Saved VLC connection forgotten.")).toHaveAttribute("role", "status");
});

it("pauses remembered tracking while waiting for a closed player", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, enabled: true, state: "degraded", error_code: "vlc_unavailable", automatic_enabled: true, credential_saved: true });
  render(<Connections connection={connection} />);
  expect(await screen.findByText(/Waiting for VLC/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Pause automatic tracking" }));
  await waitFor(() => expect(disableVlc).toHaveBeenCalledWith(connection));
  expect(await screen.findByText("Automatic tracking paused.")).toHaveAttribute("role", "status");
  expect(screen.getByRole("heading", { name: "VLC" })).toHaveFocus();
});

it("announces acknowledged setup without stealing focus from a later choice", async () => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, automatic_enabled: false, credential_saved: false });
  let complete!: () => void;
  vi.mocked(setupAutomaticVlc).mockImplementation(() => new Promise(resolve => { complete = resolve; }));
  render(<><button>Outside connections</button><Connections connection={connection} /></>);
  const password = await screen.findByLabelText("VLC HTTP password");
  fireEvent.change(password, { target: { value: "synthetic-only" } });
  const submit = screen.getByRole("button", { name: "Set up automatic tracking" });
  submit.focus();
  fireEvent.click(submit);
  const outside = screen.getByRole("button", { name: "Outside connections" });
  outside.focus();
  await act(async () => complete());
  expect(screen.getByRole("status", { name: "VLC status" })).toHaveTextContent("Automatic tracking set up.");
  expect(outside).toHaveFocus();
});

it.each([
  { label: "Pause automatic tracking", command: disableVlc, error: "Disconnect did not finish." },
  { label: "Forget saved connection", command: forgetAutomaticVlc, error: "Could not remove the saved credential." },
])("keeps $label available for retry after a failed command", async ({ label, command, error }) => {
  vi.mocked(getVlcStatus).mockResolvedValue({ ...disabled, enabled: true, state: "connected",
    automatic_enabled: true, credential_saved: true });
  vi.mocked(command).mockRejectedValueOnce(new Error("private detail"));
  render(<Connections connection={connection} />);
  const retry = await screen.findByRole("button", { name: label });
  retry.focus();
  fireEvent.click(retry);
  expect(await screen.findByRole("alert")).toHaveTextContent(error);
  expect(retry).toBeEnabled();
  expect(retry).toHaveFocus();
  expect(screen.getByRole("status", { name: "VLC status" })).toBeEmptyDOMElement();
});
