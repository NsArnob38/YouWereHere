// Local display suggestions only. No provider lookup or filesystem mutation.
export type ImportEntry = {
  path: string; title: string; series_title: string; season: number; episode_number: number;
  kind: "movie" | "episode"; warning: string;
  series_id?: string;
};

const technical = /(?:^|[\s.[(_-])(?:480p|576p|720p|1080[pi]|2160p|4k|bluray|blu-ray|bdrip|brrip|webrip|web-dl|hdtv|dvdrip|x26[45]|h[ .]?26[45]|hevc|avc|flac|aac|dts|ddp|truehd)(?=$|[\s.\])_-])/i;
const tidy = (value: string) => value.replace(/\[[^\]]*\]/g, " ").replace(/[._]/g, " ").replace(/\s+/g, " ").replace(/^[\s-]+|[\s-]+$/g, "").trim();
const clean = (value: string) => {
  const index = value.search(technical);
  return tidy(index < 0 ? value : value.slice(0, index));
};
export function suggestFilename(path: string): ImportEntry {
  const stem = path.split(/[\\/]/).at(-1)!.replace(/\.(mp4|m4v|webm|mkv|mov|avi|mp3|m4a|wav|ogg|flac)$/i, "");
  const match = /(?:^|[\s._-])(?:S(\d{1,4})[ ._-]*E(\d{1,6})|(\d{1,4})x(\d{1,6}))(?=$|[\s._-])/i.exec(stem);
  const base: ImportEntry = { path, title: clean(stem).slice(0, 256) || stem.slice(0, 256), series_title: "", season: 1, episode_number: 1, kind: "movie", warning: "No season/episode pattern found. Review as a movie or set episode details." };
  if (!match) return base;
  const series = clean(stem.slice(0, match.index));
  const season = Number(match[1] ?? match[3]), episode = Number(match[2] ?? match[4]);
  const suffix = stem.slice(match.index + match[0].length);
  // Ranges/multiple episode files cannot safely become one playable episode.
  if (!series || episode < 1 || /^(?:[ ._-]*E\d|[ ._]*-\s*\d)/i.test(suffix) || /(?:^|[ ._-])S\d+E\d+/i.test(suffix)) {
    return { ...base, warning: "Ambiguous or multi-episode filename. Enter the details manually." };
  }
  return { ...base, kind: "episode", series_title: series, season, episode_number: episode,
    title: `${series} — S${String(season).padStart(2, "0")}E${String(episode).padStart(2, "0")}`.slice(0, 256), warning: "Suggested from filename. Review before adding." };
}

export function sortImports(entries: ImportEntry[]): ImportEntry[] {
  return [...entries].sort((a, b) => (a.series_title || a.title).localeCompare(b.series_title || b.title, undefined, { numeric: true, sensitivity: "base" }) ||
    a.season - b.season || a.episode_number - b.episode_number || a.path.localeCompare(b.path, undefined, { numeric: true }));
}
