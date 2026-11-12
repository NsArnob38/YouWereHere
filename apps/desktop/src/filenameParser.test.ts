import { expect, it } from "vitest";
import { sortImports, suggestFilename } from "./filenameParser";
import { planImports } from "./localMedia";

it("extracts the requested Evangelion example without quality/release tags", () => {
  const value = suggestFilename("C:\\Shows\\Neon Genesis Evangelion S01E01 1080p Bluray FLAC 2.0 x265 - Ryuuga.mkv");
  expect(value).toMatchObject({ title: "Neon Genesis Evangelion — S01E01", series_title: "Neon Genesis Evangelion", kind: "episode", season: 1, episode_number: 1 });
});

it("handles dotted names, release prefixes, alternate markers and specials", () => {
  expect(suggestFilename("C:\\[Group] Synthetic.Show.s02e10.1080p.WEB-DL.mkv")).toMatchObject({ series_title: "Synthetic Show", season: 2, episode_number: 10 });
  expect(suggestFilename("C:\\Synthetic Show 1x02 720p.mp4")).toMatchObject({ series_title: "Synthetic Show", season: 1, episode_number: 2 });
  expect(suggestFilename("C:\\Synthetic Show S00E01.mkv")).toMatchObject({ season: 0, episode_number: 1 });
});

it("flags ambiguous/ranged episodes and preserves movie years and Unicode", () => {
  for (const name of ["Show S01E01-E02.mkv", "Show S01E01-02.mkv", "S01E01.mkv", "Show S01E00.mkv", "Show S01E01E02.mkv"]) {
    expect(suggestFilename(name).kind).toBe("movie");
    expect(suggestFilename(name).warning).toMatch(/Review|manually/);
  }
  expect(suggestFilename("映画 (2020) 1080p x265.mkv").title).toBe("映画 (2020)");
  expect(suggestFilename("2001 A Space Odyssey.mkv").title).toBe("2001 A Space Odyssey");
});

it("sorts numerically and preserves actual episode gaps and multiple seasons in requests", () => {
  const entries = sortImports(["Show S02E01.mkv", "Show S01E10.mkv", "Show S01E02.mkv"].map(suggestFilename));
  expect(entries.map(file => [file.season, file.episode_number])).toEqual([[1, 2], [1, 10], [2, 1]]);
  const batches = planImports(entries);
  expect(batches).toHaveLength(2);
  expect(batches[0]).toMatchObject({ series_title: "Show", season: 1, files: [{ episode_number: 2 }, { episode_number: 10 }] });
  expect(batches[1].season).toBe(2);
});

it("splits large selections by count and UTF-8 bytes without dropping files", () => {
  const entries = Array.from({ length: 125 }, (_, i) => suggestFilename(`C:\\${"長".repeat(100)}\\Show S01E${i + 1}.mkv`));
  const batches = planImports(entries);
  expect(batches.flatMap(batch => batch.files)).toHaveLength(125);
  for (const batch of batches) { expect(batch.files.length).toBeLessThanOrEqual(50); expect(new TextEncoder().encode(JSON.stringify(batch)).length).toBeLessThanOrEqual(16384); }
  expect(() => planImports([{ ...entries[0], series_title: "" }])).toThrow();
});
