import { invoke, isTauri } from "@tauri-apps/api/core";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LocalServiceStatus } from "./LocalServiceStatus";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(), isTauri: vi.fn() }));

beforeEach(() => {
  vi.useFakeTimers();
  vi.mocked(isTauri).mockReturnValue(true);
  vi.mocked(invoke).mockImplementation(async (command) => command === "api_bootstrap"
    ? { base_url: "http://127.0.0.1:43123", token: "a".repeat(64) }
    : { phase: "ready", error_code: null });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    status: "ready", components: { api: "ready", storage: "ready" },
  }) }));
});
afterEach(() => { vi.useRealTimers(); vi.resetAllMocks(); vi.unstubAllGlobals(); });

describe("local service lifecycle", () => {
  it("retries through the restricted owned-service command", async () => {
    vi.mocked(invoke).mockImplementation(async (command) => command === "sidecar_status"
      ? { phase: "failed", error_code: "sidecar_exited" } : undefined);
    render(<LocalServiceStatus />);
    await act(async () => {});
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Restart local service" })));
    expect(invoke).toHaveBeenCalledWith("restart_sidecar");
  });
  it("identifies browser preview without invoking native commands", () => {
    vi.mocked(isTauri).mockReturnValue(false);
    render(<LocalServiceStatus />);
    expect(screen.getByRole("status")).toHaveTextContent("Desktop preview");
    expect(invoke).not.toHaveBeenCalled();
  });

  it("shows starting until native readiness resolves", async () => {
    let resolve!: (value: unknown) => void;
    vi.mocked(invoke).mockImplementation((command) => command === "api_bootstrap"
      ? Promise.resolve({ base_url: "http://127.0.0.1:43123", token: "a".repeat(64) })
      : new Promise((done) => { resolve = done; }));
    render(<LocalServiceStatus />);
    expect(screen.getByRole("status")).toHaveTextContent("Starting");
    await act(async () => resolve({ phase: "ready", error_code: null }));
    expect(screen.getByRole("status")).toHaveTextContent("Ready");
  });

  it("refreshes unexpected exit without exposing diagnostic details", async () => {
    render(<LocalServiceStatus />);
    await act(async () => {});
    vi.mocked(invoke).mockResolvedValue({ phase: "failed", error_code: "private-test-detail" });
    await act(async () => { vi.advanceTimersByTime(1000); });
    expect(screen.getByRole("status")).toHaveTextContent("Unavailable");
    expect(screen.queryByText(/private-test-detail/)).not.toBeInTheDocument();
  });

  it("handles IPC failure with a useful error state", async () => {
    vi.mocked(invoke).mockRejectedValue(new Error("synthetic detail"));
    render(<LocalServiceStatus />);
    await act(async () => {});
    expect(screen.getByRole("status")).toHaveTextContent("Restart MediaMark");
  });

  it("stops polling after unmount", async () => {
    const view = render(<LocalServiceStatus />);
    await act(async () => {});
    view.unmount();
    vi.mocked(invoke).mockClear();
    await act(async () => { vi.advanceTimersByTime(5000); });
    expect(invoke).not.toHaveBeenCalled();
  });

  it("does not claim readiness when authenticated HTTP fails", async () => {
    vi.mocked(fetch).mockResolvedValue({ ok: false } as Response);
    render(<LocalServiceStatus />);
    await act(async () => {});
    expect(screen.getByRole("status")).toHaveTextContent("Unavailable");
  });

  it.each([
    ["storage_in_use", "Close the other instance"],
    ["storage_unavailable", "recovery guide"],
  ])("shows an actionable storage failure: %s", async (error_code, message) => {
    vi.mocked(invoke).mockResolvedValue({ phase: "failed", error_code });
    render(<LocalServiceStatus />);
    await act(async () => {});
    expect(screen.getByRole("status")).toHaveTextContent(message);
    expect(fetch).not.toHaveBeenCalled();
  });
});
