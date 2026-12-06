import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("./LocalServiceStatus", () => ({ LocalServiceStatus: () => <span>Service preview</span> }));
afterEach(() => vi.restoreAllMocks());

it("provides real navigation with an active page and truthful unavailable state", () => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  render(<App />);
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
});
