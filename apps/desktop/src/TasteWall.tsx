import { useId, useState } from "react";
import type { ApiConnection, MediaRow } from "./api";
import { historyShow } from "./historyGroups";
import { Icon, type IconName } from "./Icon";
import { useMediaFeed } from "./useMediaFeed";
import { YouTubeCategoriesTab } from "./YouTubeCategoriesTab";

type Entry = { key: string; title: string; count: number };

function summarize(rows: MediaRow[], label: (row: MediaRow) => { key: string; title: string } | null): Entry[] {
  const groups = new Map<string, Entry>();
  for (const row of rows) {
    const group = label(row);
    if (!group) continue;
    const existing = groups.get(group.key);
    if (existing) existing.count++;
    else groups.set(group.key, { ...group, count: 1 });
  }
  return [...groups.values()].sort((a, b) => b.count - a.count);
}

function watched(row: MediaRow) {
  return (row.active_time_ms ?? 0) > 0 || (row.position_ms ?? 0) > 0 || row.completed;
}

function Shelf({ title, icon, items, unit, empty, theme }: {
  title: string; icon: IconName; items: Entry[]; unit: string; empty: string; theme: string;
}) {
  return <section className={`taste-shelf taste-${theme}`}>
    <header><Icon name={icon} /><h2>{title}</h2></header>
    {items.length ? <ul>{items.slice(0, 8).map((item, index) => <li key={item.key} data-tone={index % 3}>
      <h3>{item.title}</h3><p>{item.count} {unit}{item.count === 1 ? "" : "s"}</p>
    </li>)}</ul> : <p className="taste-empty">{empty}</p>}
  </section>;
}

export function TasteWall({ connection, manageAccount, playerActive }: {
  connection: ApiConnection | null; manageAccount: () => void; playerActive: boolean;
}) {
  const [tab, setTab] = useState<"overview" | "youtube">("overview");
  const id = useId();
  const tabs = [{ key: "overview", label: "Overview" }, { key: "youtube", label: "YouTube categories" }] as const;
  return <section className="taste-page" aria-labelledby="taste-title">
    <header className="taste-hero">
      <h1 id="taste-title">Taste Wall<span className="greeting-dot">.</span></h1>
      <button type="button" disabled={playerActive} onClick={manageAccount}>Manage account</button>
    </header>
    <div className="taste-tabs" role="tablist" aria-label="Taste Wall">
      {tabs.map(({ key, label }, index) => <button type="button" key={key} role="tab" id={id + key}
        tabIndex={tab === key ? 0 : -1} aria-selected={tab === key} aria-controls={id + key + "-panel"}
        onClick={() => setTab(key)} onKeyDown={event => {
          const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
            : event.key === "ArrowLeft" || event.key === "ArrowRight" ? 1 - index : null;
          if (next === null) return;
          event.preventDefault();
          setTab(tabs[next].key);
          document.getElementById(id + tabs[next].key)?.focus();
        }}>{label}</button>)}
    </div>
    <div role="tabpanel" id={id + "overview-panel"} aria-labelledby={id + "overview"} hidden={tab !== "overview"} tabIndex={0}>
      {tab === "overview" && <TasteOverview connection={connection} />}
    </div>
    <div role="tabpanel" id={id + "youtube-panel"} aria-labelledby={id + "youtube"} hidden={tab !== "youtube"} tabIndex={0}>
      {tab === "youtube" && <YouTubeCategoriesTab connection={connection} />}
    </div>
  </section>;
}

function TasteOverview({ connection }: { connection: ApiConnection | null }) {
  const local = useMediaFeed(connection, "sessions", true, "local");
  const youtube = useMediaFeed(connection, "sessions", true, "youtube");
  const localRows = (local.page?.items ?? []).filter(watched);
  const youtubeRows = (youtube.page?.items ?? []).filter(watched);
  const shows = summarize(localRows, historyShow);
  const channels = summarize(youtubeRows, row => row.youtube_channel
    ? { key: row.youtube_channel.toLowerCase(), title: row.youtube_channel } : null).slice(0, 3);
  const types = summarize(localRows, row => {
    if (historyShow(row)) return { key: "episode", title: "TV episodes" };
    if (row.playable_kind === "movie" && row.identity_status === "confirmed") return { key: "movie", title: "Movies" };
    return { key: "local", title: "Local videos" };
  });
  const ready = local.page && youtube.page;
  const failed = local.failed || youtube.failed;

  return <>
    {!connection ? <p role="status">Waiting for the local service…</p>
      : failed ? <div className="empty-state"><p role="alert">Couldn’t load your taste wall.</p>
        <button onClick={() => { local.retry(); youtube.retry(); }}>Retry</button></div>
      : !ready ? <p role="status">Loading recent viewing…</p> : <>
        <p className="taste-window">{local.page?.next_cursor || youtube.page?.next_cursor
          ? "Based on up to 50 recent items per source." : "Based on recent items recorded on this device."}</p>
        <div className="taste-shelves">
          <Shelf title="Shows" icon="film" items={shows} unit="episode" theme="shows"
            empty="Tracked episodes will appear here as you watch." />
          <div className="taste-side">
            <Shelf title="Top YouTube channels" icon="play" items={channels} unit="video" theme="channels"
              empty="Revisit a watched video with the updated extension to record its channel." />
            <Shelf title="Video types" icon="library" items={types} unit="item" theme="types"
              empty="Video types will appear here as activity is recorded." />
          </div>
        </div>
      </>}
  </>;
}
