import { useEffect, useId, useRef, useState } from "react";
import { getMediaPage, LocalApiError, type ApiConnection, type HistorySource, type MediaPage } from "./api";
import { historyDate, historyGroups, historyKey, mergeHistory, type HistoryGroup } from "./historyGroups";
import { Icon } from "./Icon";
import { localFromHistory, type LocalItem } from "./localMedia";
import { MediaCard, type HistoryPlayer } from "./MediaCard";
import { useMediaFeed } from "./useMediaFeed";

const sources: { id: HistorySource; label: string }[] = [
  { id: "all", label: "All activity" },
  { id: "youtube", label: "YouTube" },
  { id: "local", label: "Local files" },
];

function countRows(group: HistoryGroup): number {
  return group.rows.length + (group.children?.reduce((sum, child) => sum + countRows(child), 0) ?? 0);
}

function HistoryDisclosure({ group, connection, local, initiallyOpen, historyPlayer }: {
  group: HistoryGroup; connection: ApiConnection; local: boolean; initiallyOpen: boolean; historyPlayer?: HistoryPlayer;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  const panelId = useId();
  const count = countRows(group);
  return <section className="history-group">
    <button type="button" className="history-group-button" aria-expanded={open} aria-controls={panelId}
      onClick={() => setOpen(value => !value)}>
      <span className="history-chevron"><Icon name="arrow" /></span>
      <Icon name={local ? "folder" : "clock"} />
      <span className="history-group-label"><strong>{group.title}</strong>{group.detail && <span>{group.detail}</span>}</span>
      <span className="history-count">{count} {count === 1 ? "item" : "items"}</span>
    </button>
    <div id={panelId} className="history-group-panel" hidden={!open}>
      {open && <>
        {group.children?.map(child => <HistoryDisclosure key={child.key} group={child}
          connection={connection} local={local} initiallyOpen={false} historyPlayer={historyPlayer} />)}
        {group.rows.length > 0 && <ul className="media-grid">{group.rows.map(row => <MediaCard
          key={historyKey(row)} row={row} connection={connection} watchTime={historyDate(row, local)} historyPlayer={historyPlayer} />)}</ul>}
      </>}
    </div>
  </section>;
}

function HistoryFeed({ connection, source, onPlay, playerActive }: {
  connection: ApiConnection; source: HistorySource; onPlay?: (item: LocalItem) => void; playerActive: boolean;
}) {
  const latest = useMediaFeed(connection, "sessions", true, source);
  const [older, setOlder] = useState<MediaPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [olderFailed, setOlderFailed] = useState(false);
  const request = useRef<AbortController | null>(null);
  const opening = useRef<AbortController | null>(null);
  const [pendingSession, setPendingSession] = useState<string | null>(null);
  const [playError, setPlayError] = useState<HistoryPlayer["error"]>(null);
  useEffect(() => {
    setOlder(null);
    setLoading(false);
    setOlderFailed(false);
    setPendingSession(null);
    setPlayError(null);
    return () => {
      request.current?.abort();
      opening.current?.abort();
      opening.current = null;
    };
  }, [connection]);
  useEffect(() => {
    if (!latest.page) return;
    const refreshed = new Map(latest.page.items.map(row => [historyKey(row), row]));
    setOlder(previous => previous && {
      ...previous,
      items: previous.items.map(row => refreshed.get(historyKey(row)) ?? row),
    });
  }, [latest.page]);
  const next = older ? older.next_cursor : latest.page?.next_cursor;
  const rows = mergeHistory(older?.items ?? [], latest.page?.items ?? []);
  const groups = historyGroups(rows, source);

  async function openLocal(session: string) {
    if (!onPlay || playerActive || opening.current) return;
    const controller = new AbortController();
    opening.current = controller;
    setPendingSession(session);
    setPlayError(null);
    try {
      const item = await localFromHistory(connection, session, AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]));
      if (!controller.signal.aborted) onPlay(item);
    } catch (error) {
      if (!controller.signal.aborted) {
        const message = error instanceof LocalApiError && error.code === "local_file_missing"
          ? "The file was moved or deleted." : "MediaMark could not open this saved file.";
        setPlayError({ session, message });
      }
    } finally {
      if (opening.current === controller) {
        opening.current = null;
        setPendingSession(null);
      }
    }
  }

  const historyPlayer = onPlay ? {
    play: (session: string) => void openLocal(session),
    disabled: playerActive || pendingSession !== null, pending: pendingSession, error: playError,
  } : undefined;

  async function loadOlder() {
    if (!next || loading) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setOlderFailed(false);
    try {
      const page = await getMediaPage(connection, "sessions", next,
        AbortSignal.any([controller.signal, AbortSignal.timeout(6000)]), source);
      if (!controller.signal.aborted) {
        setOlder(previous => ({
          items: mergeHistory(page.items, previous?.items ?? rows), next_cursor: page.next_cursor,
        }));
      }
    } catch {
      if (!controller.signal.aborted) setOlderFailed(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return <>
    {latest.failed && <div role="alert" className="empty-state error-state">
      <p>Unable to load your latest activity.</p><button onClick={latest.retry}>Retry history</button>
    </div>}
    {!latest.page && !latest.failed && !older && <div role="status" className="empty-state">Loading history…</div>}
    {latest.page && !rows.length && <div className="empty-state"><Icon name="history" /><p>No activity in this view yet.</p></div>}
    {groups.length > 0 && <>
      <p className="history-scope">{rows.length} {rows.length === 1 ? "item" : "items"} loaded</p>
      <div className="history-groups">{groups.map((group, index) => <HistoryDisclosure key={group.key} group={group}
        local={source === "local"} connection={connection} initiallyOpen={index === 0} historyPlayer={historyPlayer} />)}</div>
    </>}
    {next && <div className="pagination">
      <button type="button" disabled={loading} onClick={() => void loadOlder()}>
        {loading ? "Loading older activity…" : olderFailed ? "Retry older activity" : "Load older activity"}
      </button>
      {olderFailed && <p role="alert">Unable to load older activity.</p>}
    </div>}
  </>;
}

export function History({ connection, onPlay, playerActive = false }: {
  connection: ApiConnection; onPlay?: (item: LocalItem) => void; playerActive?: boolean;
}) {
  const [source, setSource] = useState<HistorySource>("all");
  return <section className="history-view" aria-label="Watch history">
    <nav aria-label="History source" className="history-sources">
      {sources.map(({ id, label }) => <button key={id} type="button" aria-pressed={source === id}
        onClick={() => setSource(id)}>{label}</button>)}
    </nav>
    <HistoryFeed key={source} connection={connection} source={source} onPlay={onPlay} playerActive={playerActive} />
  </section>;
}
