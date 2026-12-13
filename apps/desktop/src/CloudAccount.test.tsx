import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { apiGet, LocalApiError } from "./api";
import { CloudAccount } from "./CloudAccount";

vi.mock("./api", async importOriginal => ({ ...await importOriginal<typeof import("./api")>(), apiGet: vi.fn() }));
const connection = { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) };
const enter = vi.fn();

beforeEach(() => { vi.mocked(apiGet).mockReset(); enter.mockReset(); });

function welcome(activeConnection = connection) {
  render(<CloudAccount connection={activeConnection} service={null} enter={enter} returning={false} />);
}

it("opens the offline workspace without an account request", () => {
  render(<CloudAccount connection={null} service={null} enter={enter} returning={false} />);
  fireEvent.click(screen.getByRole("button", { name: "Continue as guest" }));
  expect(enter).toHaveBeenCalledOnce();
  expect(apiGet).not.toHaveBeenCalled();
});

it("signs in with an existing email and clears the password on submission", async () => {
  vi.mocked(apiGet).mockResolvedValueOnce({ state: "signed_out" })
    .mockResolvedValueOnce({ state: "signed_in", email: "fixture@example.test" });
  welcome();
  fireEvent.click(await screen.findByRole("button", { name: "Sign in with email" }));
  fireEvent.change(screen.getByLabelText("Account email"), { target: { value: "fixture@example.test" } });
  const password = screen.getByLabelText("Account password");
  fireEvent.change(password, { target: { value: "fixture-password" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(password).toHaveValue("");
  await waitFor(() => expect(enter).toHaveBeenCalledOnce());
});

it("keeps a remembered sign-in after a failed explicit verification", async () => {
  vi.mocked(apiGet).mockResolvedValueOnce({ state: "saved", email: "fixture@example.test" })
    .mockRejectedValueOnce(new LocalApiError("account_unavailable"))
    .mockResolvedValueOnce({ state: "signed_out" });
  welcome();
  const resume = await screen.findByRole("button", { name: "Continue as fixture@example.test" });
  expect(apiGet).toHaveBeenCalledTimes(1);
  fireEvent.click(resume);
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(resume).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Sign out on this device" }));
  expect(await screen.findByRole("button", { name: "Continue with Google" })).toBeEnabled();
  expect(enter).not.toHaveBeenCalled();
});

it("enters after the local service completes Google sign-in", async () => {
  vi.mocked(apiGet).mockResolvedValueOnce({ state: "signed_out" })
    .mockResolvedValueOnce({ state: "google_pending" })
    .mockResolvedValueOnce({ state: "signed_in", email: "fixture@example.test" });
  welcome();
  const button = screen.getByRole("button", { name: "Continue with Google" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  await waitFor(() => expect(enter).toHaveBeenCalledOnce());
  expect(vi.mocked(apiGet).mock.calls.map(call => call[1])).toEqual([
    "/api/v1/account", "/api/v1/account/google-start", "/api/v1/account/google-status",
  ]);
});

it("reports that the provider is disabled and keeps guest entry available", async () => {
  vi.mocked(apiGet).mockResolvedValueOnce({ state: "signed_out" })
    .mockRejectedValueOnce(new LocalApiError("account_google_disabled"));
  welcome();
  const button = screen.getByRole("button", { name: "Continue with Google" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("Google sign-in needs to be enabled");
  fireEvent.click(screen.getByRole("button", { name: "Continue as guest" }));
  expect(enter).toHaveBeenCalledOnce();
});
