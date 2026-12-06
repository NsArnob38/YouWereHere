import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ApiConnection } from "./api";
import { libraryGroups, groupEpisodes, localInVlc, type GroupPage, type EpisodePage, type LibraryGroup, type LocalItem } from "./localMedia";
import { MediaArtwork } from "./MediaArtwork";
import { formatPosition } from "./Dashboard";

export function LibraryBrowser({ connection, revision, onPlay, playerActive, searchRequest = 0 }: {
  connection: ApiConnection; revision: number; onPlay: (item: LocalItem) => void; playerActive: boolean; searchRequest?: number;
}) {
  const [search, setSearch] = useState(""), [kind, setKind] = useState(""), [cursor, setCursor] = useState<string | null>(null);
  const [selected, setSelected] = useState<LibraryGroup | null>(null), [season, setSeason] = useState("");
  const [episodes, setEpisodes] = useState<EpisodePage | null>(null), [groups, setGroups] = useState<GroupPage | null>(null);
  const [loading, setLoading] = useState(true), [error, setError] = useState(false), [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false), [notice, setNotice] = useState("");
  const searchInput = useRef<HTMLInputElement>(null), detailHeading = useRef<HTMLHeadingElement>(null);
  const previousSelection = useRef(selected), handledSearch = useRef(0);
  useLayoutEffect(() => {
    if (selected !== previousSelection.current) {
      (selected ? detailHeading.current : searchInput.current)?.focus();
      previousSelection.current = selected;
    }
  }, [selected]);
  useEffect(() => {
    if (searchRequest === handledSearch.current) return;
    handledSearch.current = searchRequest;
    if (!searchRequest) return;
    setSelected(null); setSeason(""); setCursor(null);
    searchInput.current?.focus();
  }, [searchRequest]);
  useEffect(() => {
    let active = true, pending = false; let controller: AbortController | null = null;
    setLoading(true); setError(false); setEpisodes(null); setGroups(null);
    const load = async () => {
      if (pending) return; pending = true; controller = new AbortController();
      const timeout = setTimeout(() => controller?.abort(), 5000);
      try {
        if (selected) { const value = await groupEpisodes(connection, selected.id, season, cursor, controller.signal); if (active) setEpisodes(value); }
        else { const value = await libraryGroups(connection, search, kind, cursor, controller.signal); if (active) setGroups(value); }
        if (active) { setLoading(false); setError(false); }
      } catch { if (active) { setError(true); setLoading(false); } }
      finally { clearTimeout(timeout); pending = false; }
    };
    void load(); const timer = setInterval(() => void load(), 3000);
    return () => { active = false; controller?.abort(); clearInterval(timer); };
  }, [connection, revision, search, kind, cursor, selected, season, retry]);
  const open = (group: LibraryGroup) => { setSelected(group); setSeason(""); setCursor(null); setNotice(""); };
  return <section className="library-browser" aria-label="Browse your library">
    {selected ? <>
      <button className="library-back" onClick={() => { setSelected(null); setCursor(null); setSeason(""); }}>← All shows & movies</button>
      <div className="show-hero"><MediaArtwork seed={selected.id} hero /><div className="show-hero-copy"><p className="eyebrow">YOUR LOCAL {selected.kind === "series" ? "SERIES" : selected.kind.toUpperCase()}</p><h2 ref={detailHeading} tabIndex={-1}>{selected.title}</h2><p>{selected.playable_count} {selected.kind === "series" ? "imported episodes" : "playable item"} · Local library</p><p>{selected.kind === "series" ? "Select an episode to continue from its own saved position." : "Play this title from its saved position."}</p></div></div>
      <div className="episode-heading"><h3>{selected.kind === "series" ? "Episodes" : "Play this title"}</h3>{selected.kind === "series" && <label>Season<select aria-label="Season" value={season} onChange={event => { setSeason(event.target.value); setCursor(null); }}><option value="">All seasons</option>{episodes?.seasons.map(number => <option key={number} value={number}>{number === 0 ? "Specials" : `Season ${number}`}</option>)}</select></label>}</div>
    </> : <>
      <div className="library-browse-heading"><div><p className="eyebrow">ON YOUR SHELF</p><h2>Shows & movies</h2><p>One place for each title. Open a show to find its seasons and episodes.</p></div></div>
      <div className="library-filters"><label className="library-search">Find a show or movie<input ref={searchInput} id="library-search" type="search" maxLength={200} value={search} onChange={event => { setSearch(event.target.value); setCursor(null); }} placeholder="Search your library…" /></label><label>Show<select value={kind} onChange={event => { setKind(event.target.value); setCursor(null); }}><option value="">All titles</option><option value="series">TV & shows</option><option value="movie">Movies</option></select></label></div>
    </>}
    {loading && <p role="status">Loading your library…</p>}
    {error && <p role="alert">Could not load this library page. <button onClick={() => setRetry(n => n + 1)}>Retry</button></p>}
    {!selected && groups && <>{!groups.items.length ? <div className="library-empty"><h3>{search || kind ? "No matching titles" : "Your next watch belongs here"}</h3><p>{search || kind ? "Try a different search or filter." : "Add a folder or local files to start building your library."}</p></div> : <ul className="poster-grid">{groups.items.map(group => <li key={group.id}><button className="poster-card" aria-label={`Open ${group.title}`} onClick={() => open(group)}><div className="poster-picture"><MediaArtwork seed={group.id} /><span className="poster-kind">{group.kind === "series" ? "SERIES" : group.kind.toUpperCase()}</span><span className="poster-letter" aria-hidden="true">{group.title.slice(0, 1)}</span><span className="poster-open" aria-hidden="true">↗</span><span className="poster-title">{group.title}</span></div><h3>{group.title}</h3><p>{group.kind === "series" ? `${group.playable_count} episodes` : group.kind === "movie" ? "Local movie" : "Local media"}</p></button></li>)}</ul>}</>}
    {selected && episodes && <ul className="episode-list">{episodes.items.length ? episodes.items.map(item => <li key={item.id}><div className="episode-number">{item.kind === "episode" ? <><span>{item.season_number === null ? "EPISODE" : `S${String(item.season_number).padStart(2, "0")}`}</span><strong>{item.episode_number !== null ? `E${String(item.episode_number).padStart(2, "0")}` : item.absolute_number ?? "?"}</strong></> : <strong>▶</strong>}</div><div className="episode-copy"><h4>{item.title}</h4><p>{item.last_session_id ? `Saved at ${formatPosition(item.position_ms)}` : "Not played yet"}</p></div><div className="episode-actions"><button className="primary-button" disabled={busy || playerActive} onClick={() => onPlay(item)}>Play here</button><button disabled={busy || playerActive} onClick={async () => { setBusy(true); setNotice(""); try { await localInVlc(connection, item.id); setNotice("VLC opened at the verified shared position."); } catch { setNotice("VLC could not confirm playback. Check Connections and try again."); } finally { setBusy(false); } }}>Open in VLC</button></div></li>) : <li>No imported episodes in this season.</li>}</ul>}
    {notice && <p role="status">{notice}</p>}
    {playerActive && <p className="library-hint">Save & close the current player before opening another file. Use the player's Previous / Next episode controls to switch directly.</p>}
    <div className="pagination">{cursor && <button onClick={() => setCursor(null)}>First page</button>}{(selected ? episodes?.next_cursor : groups?.next_cursor) && <button onClick={() => setCursor((selected ? episodes?.next_cursor : groups?.next_cursor) ?? null)}>More {selected ? "episodes" : "titles"}</button>}</div>
  </section>;
}
