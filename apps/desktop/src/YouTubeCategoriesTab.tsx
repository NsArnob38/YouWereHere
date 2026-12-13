import { useEffect, useMemo, useState } from "react";
import { getYouTubeCategoryPage, type ApiConnection, type YouTubeCategoryVideo } from "./api";
import { Icon } from "./Icon";
import { youtubeCategories, type CategoryGroup } from "./youtubeCategories";

const videoDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const rowsPerGroup = 30;
type Kind = "topic" | "documentary" | "mystery";

function CategoryDisclosure({ group, total, index, kind }: {
  group: CategoryGroup; total?: number; index: number; kind: Kind;
}) {
  const [open, setOpen] = useState(false);
  const [visible, setVisible] = useState(rowsPerGroup);
  const count = group.videos.length;
  const estimated = kind === "topic" ? group.videos.filter(video => video.estimated).length : 0;
  const factChecks = kind === "mystery" ? group.videos.filter(video => video.debunked).length : 0;
  return <li data-tone={index % 3}>
    <details onToggle={event => setOpen(event.currentTarget.open)}>
      <summary className="category-summary">
        <span className="taste-category-label">
          <strong>{group.title}</strong>
          <span className="category-count">
            {count} {count === 1 ? "video" : "videos"}
            {estimated > 0 && <> · {estimated} estimated</>}
            {factChecks > 0 && <> · {factChecks} {factChecks === 1 ? "fact-check" : "fact-checks"}</>}
          </span>
        </span>
        {total !== undefined && <meter aria-label={group.title} aria-valuetext={count + " of " + total + " videos"}
          min={0} max={total} value={count} />}
      </summary>
      {open && <div className="category-video-list">
        <ul>{group.videos.slice(0, visible).map(({ row, estimated: videoEstimated, debunked }) => {
          const date = row.started_at ? new Date(row.started_at) : null;
          const detail = [
            row.youtube_channel,
            date && Number.isFinite(date.getTime()) ? videoDate.format(date) : null,
            kind === "topic" && videoEstimated ? "Estimated" : null,
            kind === "mystery" && debunked ? "Fact-check" : null,
          ].filter(Boolean).join(" · ");
          return <li key={row.youtube_video_id}>
            <strong>{row.title === "Unmatched media" ? "Untitled YouTube video" : row.title}</strong>
            {detail && <span>{detail}</span>}
          </li>;
        })}</ul>
        {visible < count && <button type="button" onClick={() => setVisible(value => value + rowsPerGroup)}>Show more videos</button>}
      </div>}
    </details>
  </li>;
}

function CategorySection({ title, groups, kind, total, empty }: {
  title: string; groups: CategoryGroup[]; kind: Kind; total?: number; empty: string;
}) {
  return <section className="taste-shelf taste-types taste-categories">
    <header><Icon name={kind === "documentary" ? "film" : kind === "mystery" ? "search" : "library"} /><h2>{title}</h2></header>
    {groups.length ? <ul>{groups.map((group, index) => <CategoryDisclosure
      key={group.key} group={group} total={total} index={index} kind={kind} />)}</ul>
      : <p className="taste-empty">{empty}</p>}
  </section>;
}

export function YouTubeCategoriesTab({ connection }: { connection: ApiConnection | null }) {
  const [rows, setRows] = useState<YouTubeCategoryVideo[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  const groups = useMemo(() => youtubeCategories(rows ?? []), [rows]);

  useEffect(() => {
    setRows(null);
    setFailed(false);
    if (!connection) return;
    const controller = new AbortController();
    async function load(activeConnection: ApiConnection) {
      // Let StrictMode clean up the first effect before requesting history.
      await Promise.resolve();
      if (controller.signal.aborted) return;
      const items: YouTubeCategoryVideo[] = [];
      let cursor: string | null = null;
      try {
        do {
          const page = await getYouTubeCategoryPage(activeConnection, cursor,
            AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]));
          if (controller.signal.aborted) return;
          if (cursor !== null && page.next_cursor !== null && page.next_cursor <= cursor) {
            throw new Error("YouTube history cursor did not advance");
          }
          items.push(...page.items);
          cursor = page.next_cursor;
        } while (cursor !== null);
        items.sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? "") ||
          b.first_ingest_ordinal - a.first_ingest_ordinal);
        setRows(items);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load(connection);
    return () => controller.abort();
  }, [connection, revision]);

  if (!connection) return <p role="status">Waiting for the local service…</p>;
  if (failed) return <div className="empty-state"><p role="alert">Couldn’t load the full YouTube history.</p>
    <button type="button" onClick={() => setRevision(n => n + 1)}>Retry</button></div>;
  if (!rows) return <p role="status">Sorting all saved YouTube videos…</p>;
  return <>
    <div className="category-tab-toolbar">
      <p>{rows.length} distinct YouTube {rows.length === 1 ? "video" : "videos"} from saved history</p>
      <button type="button" onClick={() => setRevision(n => n + 1)}>Refresh categories</button>
    </div>
    <div className="category-tab-grid">
      <CategorySection title="Topics" groups={groups.topics} total={rows.length} kind="topic" empty="No YouTube videos saved yet." />
      <div className="taste-side">
        <CategorySection title="Documentaries" groups={groups.documentaries} kind="documentary" empty="No documentaries identified in saved history." />
        <CategorySection title="Conspiracy & Mystery" groups={groups.mysteries} kind="mystery" empty="No conspiracy or mystery videos identified in saved history." />
      </div>
    </div>
  </>;
}
