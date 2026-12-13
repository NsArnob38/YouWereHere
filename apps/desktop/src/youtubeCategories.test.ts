import { expect, it } from "vitest";
import type { MediaRow } from "./api";
import { classifyYouTubeVideo, youtubeCategories } from "./youtubeCategories";

const row: MediaRow = {
    playable_id: "fixture", device_id: "device", title: "Fixture", source: "youtube",
    identity_status: "confirmed", position_ms: 5000, completed: false,
};

it("uses provider labels to resolve close calls and keeps unclear titles uncategorized", () => {
  expect(youtubeCategories([
    { ...row, title: "Movie trailer that looks like gameplay", youtube_category: "Film & Animation" },
    { ...row, title: "Official Movie Trailer" },
    { ...row, title: "A speedrun of the campaign" },
    { ...row, title: "Gameplay and official audio" },
    { ...row, title: "A day with friends" },
    { ...row, title: "The comeback", youtube_channel: "@FixtureCS2" },
    { ...row, title: "A remix", youtube_channel: "@FixtureCS2", youtube_category: "Music" },
  ]).topics.map(({ key, title, videos }) => ({ key, title, count: videos.length,
    estimated: videos.filter(video => video.estimated).length }))).toEqual([
    { key: "film & tv", title: "Film & TV", count: 2, estimated: 1 },
    { key: "gaming", title: "Gaming", count: 2, estimated: 2 },
    { key: "uncategorized", title: "Uncategorized", count: 2, estimated: 0 },
    { key: "music", title: "Music", count: 1, estimated: 0 },
  ]);
});

it("uses specific title evidence over broad provider labels and works from saved titles", () => {
  expect(classifyYouTubeVideo({ ...row, title: "Battle of Stalingrad: Full Documentary", youtube_category: "Education" }))
    .toMatchObject({ topic: "History", estimated: true, format: "Documentary", documentaryTopic: "War & geopolitics" });
  expect(classifyYouTubeVideo({ ...row, title: "How to Build Your First Gaming PC" }))
    .toMatchObject({ topic: "Technology", format: "Tutorial" });
  expect(classifyYouTubeVideo({ ...row, title: "World Premiere: Official Trailer", youtube_category: "Gaming" }))
    .toMatchObject({ topic: "Gaming", format: "Trailer", estimated: false });
  expect(classifyYouTubeVideo({ ...row, title: "They never told you the secret", youtube_category: "constructor" }))
    .toMatchObject({ topic: "Uncategorized", estimated: false });
});

it("keeps documentary format and mystery subject independent of the main-topic count", () => {
  const rows = [
    { ...row, title: "The Roswell Incident: A Documentary" },
    { ...row, title: "Debunking the Moon Landing Hoax" },
    { ...row, title: "Beneath the surface", youtube_description: "This documentary explores wildlife in the deep ocean." },
    { ...row, title: "Apollo 11 Documentary", youtube_description: "Includes a clip from our previous UFO episode." },
  ];
  const result = youtubeCategories(rows);
  expect(result.topics.reduce((sum, item) => sum + item.videos.length, 0)).toBe(rows.length);
  expect(result.documentaries.map(group => group.title)).toEqual([
    "History & archaeology", "Nature & wildlife", "Science & space",
  ]);
  expect(result.mysteries.find(group => group.title === "Debunking & fact-checking")?.videos)
    .toMatchObject([{ row: rows[1], debunked: true }]);
  expect(result.mysteries.find(group => group.title === "UFOs & extraterrestrials")?.videos)
    .toMatchObject([{ row: rows[0] }]);
  expect(classifyYouTubeVideo({ ...row, title: "Fact-checking a UFO sighting" }))
    .toMatchObject({ mysteryTopic: "UFOs & extraterrestrials", debunked: true });
});
