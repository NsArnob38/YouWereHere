import { createRef } from "react";
import { render, fireEvent, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { PlayerTools } from "./PlayerTools";
import { subtitleVtt } from "./subtitles";

it("clamps skips, changes speed, and scopes shortcuts away from form controls", () => {
  const video = document.createElement("video");
  Object.defineProperties(video, { duration: { value: 30 }, readyState: { value: 1 } });
  video.currentTime = 5;
  const media = createRef<HTMLVideoElement>(); media.current = video;
  const region = document.createElement("div"); region.className = "local-player"; region.append(video); document.body.append(region);
  const view = render(<PlayerTools media={media} disabled={false} />, { container: region.appendChild(document.createElement("div")) });
  fireEvent.click(screen.getByRole("button", { name: "Back 10 seconds" })); expect(video.currentTime).toBe(0);
  video.currentTime = 28; fireEvent.click(screen.getByRole("button", { name: "Forward 10 seconds" })); expect(video.currentTime).toBe(30);
  fireEvent.change(screen.getByLabelText("Playback speed"), { target: { value: "1.5" } }); expect(video.playbackRate).toBe(1.5);
  video.currentTime = 15; fireEvent.keyDown(region, { key: "j" }); expect(video.currentTime).toBe(5);
  const input = document.createElement("input"); region.append(input); fireEvent.keyDown(input, { key: "l" }); expect(video.currentTime).toBe(5);
  const nativeKey = new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true, cancelable: true });
  video.dispatchEvent(nativeKey); expect(nativeKey.defaultPrevented).toBe(false); expect(video.currentTime).toBe(5);
  const edit = document.createElement("div"); edit.setAttribute("contenteditable", "plaintext-only"); region.append(edit);
  fireEvent.keyDown(edit, { key: "l" }); expect(video.currentTime).toBe(5);
  const modified = new KeyboardEvent("keydown", { key: "l", ctrlKey: true, bubbles: true, cancelable: true });
  region.dispatchEvent(modified); expect(modified.defaultPrevented).toBe(false); expect(video.currentTime).toBe(5);
  view.unmount(); region.remove();
});

it("converts bounded local SRT/VTT cues to plain text without remote styling", () => {
  expect(subtitleVtt("1\n00:00:01,000 --> 00:00:02,000\n<i>Hello</i>\n")).toBe("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello\n");
  expect(subtitleVtt("WEBVTT\n\n00:01.000 --> 00:02.000\nHello\n")).toContain("Hello");
  expect(() => subtitleVtt("x".repeat(1024 * 1024 + 1))).toThrow();
  expect(() => subtitleVtt("no timing")).toThrow();
});
