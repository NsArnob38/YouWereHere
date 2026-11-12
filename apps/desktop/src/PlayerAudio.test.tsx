import { createRef } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { PlayerAudio } from "./PlayerAudio";

it("leaves volume to native controls and never introduces a second volume bar", () => {
  const video = document.createElement("video"); video.volume = 0; video.muted = true;
  const media = createRef<HTMLVideoElement>(); media.current = video;
  const { unmount } = render(<PlayerAudio media={media} />);
  expect(screen.queryByRole("slider")).not.toBeInTheDocument();
  expect(video.muted).toBe(true); expect(video.volume).toBe(0);
  video.muted = true; fireEvent(video, new Event("volumechange"));
  expect(screen.queryByRole("button", { name: "Unmute" })).not.toBeInTheDocument();
  expect(video.currentTime).toBe(0);
  unmount();
});
