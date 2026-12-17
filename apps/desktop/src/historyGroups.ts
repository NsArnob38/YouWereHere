import type { HistorySource, MediaRow } from "./api";
import { suggestFilename } from "./filenameParser";

export type HistoryGroup = {
  key: string;
  title: string;
  detail?: string;
  rows: (MediaRow & { episodeLabel?: string })[];
  children?: HistoryGroup[];
  kind?: "anime-show" | "anime-season";
  coverId?: string;
};

export function historyKey(row: MediaRow) {
  return row.history_key ?? row.id ?? `${row.playable_id}:${row.device_id}`;
}

export function mergeHistory(older: MediaRow[], latest: MediaRow[]) {
  return Array.from(new Map([...older, ...latest].map(row => [historyKey(row), row])).values());
}

const dayFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "full" });
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "short" });
const seasonFolder = /^(?:season[\s._-]*|s)(\d{1,4})$/i;

function dateOf(row: MediaRow) {
  const date = row.started_at ? new Date(row.started_at) : null;
  return date && Number.isFinite(date.getTime()) ? date : null;
}

export function historyDate(row: MediaRow, includeDay: boolean) {
  const date = dateOf(row);
  if (!date) return undefined;
  return includeDay ? `${dayFormat.format(date)} · ${timeFormat.format(date)}` : timeFormat.format(date);
}

function groupBy<T>(items: T[], key: (item: T) => string) {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    const id = key(item);
    const group = groups.get(id);
    if (group) group.push(item);
    else groups.set(id, [item]);
  }
  return groups;
}

function folderOf(path?: string | null) {
  const parts = path?.replaceAll("/", "\\").split("\\");
  if (!parts || parts.length < 2) return { key: "", name: "Folder unavailable" };
  parts.pop();
  const subfolder = parts.at(-1) ?? "";
  const match = seasonFolder.exec(subfolder);
  if (match && parts.length > 2) parts.pop();
  const location = parts.length === 1 ? `${parts[0]}\\` : parts.join("\\");
  return {
    key: location.toLowerCase(),
    name: parts.length === 1 ? location : parts.at(-1) || location,
    detail: location,
    season: match ? Number(match[1]) : undefined,
  };
}

function seasonOf(row: MediaRow, folder: ReturnType<typeof folderOf>) {
  if (row.playable_kind === "episode" && typeof row.season_number === "number" &&
      Number.isInteger(row.season_number) && row.season_number >= 0) {
    return {
      number: row.season_number, show: row.series_title || folder.name,
      seriesKey: row.series_id ? `id:${row.series_id}` : `name:${(row.series_title || folder.name).toLowerCase()}`,
    };
  }
  if (!row.file_path || (row.playable_kind === "movie" && row.identity_status === "confirmed")) return null;
  const suggestion = suggestFilename(row.file_path);
  const number = suggestion.kind === "episode" ? suggestion.season : folder.season;
  if (number === undefined) return null;
  const show = suggestion.series_title || folder.name;
  return { number, show, seriesKey: `name:${show.toLowerCase()}` };
}

export function historyShow(row: MediaRow) {
  if (row.series_id && row.series_title && row.playable_kind === "episode") {
    return { key: "catalog:" + row.series_id, title: row.series_title };
  }
  const folder = folderOf(row.file_path);
  const season = seasonOf(row, folder);
  return folder.key && season ? { key: folder.key + ":" + season.seriesKey, title: season.show } : null;
}

function folders(rows: MediaRow[]): HistoryGroup[] {
  const results = [];
  const items = rows.map(row => ({ row, folder: folderOf(row.file_path) }));
  for (const [key, matches] of groupBy(items, ({ folder }) => folder.key)) {
    const folder = matches[0].folder;
    const seasonEntries = matches.flatMap(({ row, folder: origin }) => {
      const season = seasonOf(row, origin);
      return season ? [{ row, ...season }] : [];
    });
    const seasonRows = new Set(seasonEntries.map(({ row }) => row));
    const hasMultipleShows = new Set(seasonEntries.map(({ seriesKey }) => seriesKey)).size > 1;
    const seasons = Array.from(groupBy(seasonEntries, entry => `${entry.seriesKey}:${entry.number}`), ([seasonKey, entries]) => {
      const { number, show } = entries[0];
      return {
        number,
        key: seasonKey, title: `Season ${number}`,
        detail: hasMultipleShows || show.toLowerCase() !== folder.name.toLowerCase() ? show : undefined,
        rows: entries.map(({ row }) => row),
      };
    });
    const children: HistoryGroup[] = seasons.sort((a, b) => a.number - b.number
      || (a.detail ?? "").localeCompare(b.detail ?? ""));
    const ungrouped = matches.map(({ row }) => row).filter(row => !seasonRows.has(row));
    if (children.length && ungrouped.length) children.push({ key: "other", title: "Other files", rows: ungrouped });
    results.push({ key, title: folder.name, detail: folder.detail, rows: children.length ? [] : ungrouped, children });
  }
  return results;
}

const animeNumbering = /^(.+?)[\s._-]+(?:season[\s._-]*(\d{1,3})[\s._-]+(?:episode|ep\.?)|s(\d{1,3})[\s._-]*e|episode|ep\.?)[\s._-]*(\d{1,4}(?:\.\d+)?)(?=$|[\s.:_–—-])/iu;

function animeIdentity(row: MediaRow) {
  const pageTitle = row.title.trim();
  const episodeTitle = row.episode_site === "animepahe.ch" && /\s+\|\s+Animepahe$/i.test(pageTitle)
    ? pageTitle.replace(/^Watch\s+/i, "") : pageTitle;
  const match = animeNumbering.exec(episodeTitle);
  const catalog = row.series_id && row.series_title && row.playable_kind === "episode";
  const title = catalog ? row.series_title! : match?.[1].trim();
  const seasonText = match?.[2] ?? match?.[3];
  return {
    row,
    title: title || row.title,
    name: title?.normalize("NFKC").replace(/\s+/g, " ").toLowerCase(),
    seriesId: catalog ? row.series_id! : undefined,
    season: (catalog ? row.season_number : undefined) ?? (seasonText === undefined ? null : Number(seasonText)),
    episode: (catalog ? row.episode_number : undefined) ?? (match ? Number(match[4]) : null),
  };
}

function animeShows(rows: MediaRow[]): HistoryGroup[] {
  const episodes = rows.map(animeIdentity);
  const knownSeries = new Map<string, Set<string>>();
  for (const { name, seriesId } of episodes) {
    if (!name || !seriesId) continue;
    const identities = knownSeries.get(name) ?? new Set<string>();
    identities.add(seriesId);
    knownSeries.set(name, identities);
  }
  return Array.from(groupBy(episodes, item => {
    const identities = item.name && knownSeries.get(item.name);
    const catalogId = item.seriesId || (identities && identities.size === 1 ? [...identities][0] : null);
    if (catalogId) return `catalog:${catalogId}`;
    return item.name ? `name:${item.name}` : `unidentified:${historyKey(item.row)}`;
  }), ([key, items]) => {
    const show = items.find(item => item.seriesId) ?? items[0];
    const children: HistoryGroup[] = Array.from(
      groupBy(items, item => String(item.season)),
      ([season, entries]) => ({
        key: season,
        kind: "anime-season" as const,
        title: season === "null" ? "Episodes" : `Season ${season}`,
        rows: entries
          .sort((a, b) => (a.episode ?? Infinity) - (b.episode ?? Infinity))
          .map(({ row, episode }) => ({
            ...row,
            episodeLabel: episode === null ? row.title : `Episode ${episode}`,
          })),
      }),
    ).sort((a, b) => (a.key === "null" ? Infinity : Number(a.key)) -
      (b.key === "null" ? Infinity : Number(b.key)));
    return {
      key, kind: "anime-show", title: show.title,
      coverId: items.find(({ row }) => row.episode_cover_id)?.row.episode_cover_id,
      rows: [], children,
    };
  });
}

export function historyGroups(rows: MediaRow[], source: HistorySource): HistoryGroup[] {
  const dated = rows.map(row => ({ row, date: dateOf(row) }));
  dated.sort((a, b) => (b.date?.getTime() ?? -Infinity) - (a.date?.getTime() ?? -Infinity)
    || (b.row.first_ingest_ordinal ?? 0) - (a.row.first_ingest_ordinal ?? 0));
  if (source === "local") return folders(dated.map(({ row }) => row));
  if (source === "anime") return animeShows(dated.map(({ row }) => row));
  return Array.from(groupBy(dated, ({ date }) => date?.toDateString() ?? ""), ([key, items]) => ({
    key, title: items[0].date ? dayFormat.format(items[0].date) : "Date unavailable",
    rows: items.map(({ row }) => row),
  }));
}
