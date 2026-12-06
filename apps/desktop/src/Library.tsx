import { useEffect, useRef, useState, type FormEvent } from "react";
import { confirmMatch, getCatalog, saveCatalog, type ApiConnection, type CatalogKind, type CatalogPage, type CatalogRow } from "./api";
import { Icon } from "./Icon";
import { LocalFiles } from "./LocalFiles";
import { useFormFocus } from "./formFeedback";
import type { LocalItem } from "./localMedia";

const control = "mt-2 w-full rounded-lg border border-white/30 bg-zinc-900 px-3 py-2 text-zinc-100";
const button = "rounded-lg border border-white/30 px-4 py-2";
const kinds: CatalogKind[] = ["media-items", "playable-items", "source-assets"];
const empty: Record<CatalogKind, CatalogPage> = {
  "media-items": { items: [], next_cursor: null }, "playable-items": { items: [], next_cursor: null }, "source-assets": { items: [], next_cursor: null },
};

function Editor({ connection, category, original, parents, saving, done, cancel }: {
  connection: ApiConnection; category: "media-items" | "playable-items"; original: CatalogRow | null;
  parents: CatalogRow[]; saving: () => void; done: (form: HTMLFormElement) => void;
  cancel?: (form: HTMLFormElement) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const focus = useFormFocus();
  const title = useRef<HTMLInputElement>(null);
  const media = category === "media-items";
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setBusy(true); setFailed(false); saving();
    const editor = event.currentTarget;
    const form = new FormData(editor);
    const number = (name: string) => form.get(name) ? Number(form.get(name)) : null;
    const kind = String(form.get("kind"));
    const body = media ? { kind, canonical_title: String(form.get("title")), release_year: number("year") } : {
      kind, display_title: String(form.get("title")), media_id: original?.media_id ?? null,
      parent_media_id: kind === "episode" ? form.get("parent") || null : null,
      season_number: kind === "episode" ? number("season") : null,
      episode_number: kind === "episode" ? number("episode") : null,
      absolute_number: kind === "episode" ? number("absolute") : null,
      duration_ms: original?.duration_ms ?? null,
    };
    try { await saveCatalog(connection, category, body, original?.id); editor.reset(); done(editor); }
    catch { setFailed(true); focus({ origin: editor, destination: () => title.current }); }
    finally { setBusy(false); }
  };
  return <form onSubmit={submit} className="mt-6 space-y-4 rounded-xl border border-white/15 p-5">
    <h2 className="text-lg font-medium">{original ? "Edit" : "Add"} {media ? "title" : "playable item"}</h2>
    <fieldset disabled={busy} className="space-y-4">
    <label className="block">{media ? "Title name" : "Playable name"}<input className={control} name="title" ref={title} required maxLength={256} autoFocus={original !== null}
      defaultValue={original?.canonical_title ?? original?.display_title ?? ""} /></label>
    <label className="block">{media ? "Title type" : "Playable type"}<select name="kind" className={control} defaultValue={original?.kind ?? (media ? "series" : "movie")}>
      {(media ? ["series", "movie", "video", "track", "unknown"] : ["movie", "episode", "video", "track", "unknown"]).map(kind => <option key={kind}>{kind}</option>)}
    </select></label>
    {media ? <label className="block">Release year (optional)<input className={control} name="year" type="number" min={1800} max={9999} defaultValue={original?.release_year ?? ""} /></label>
      : <fieldset className="space-y-3"><legend className="text-sm text-zinc-300">For episodes: choose a series and season/episode numbers, or an absolute episode number.</legend>
        <label className="block">Parent series<select name="parent" className={control} defaultValue={original?.parent_media_id ?? ""}>
          <option value="">Choose a series</option>{parents.filter(row => row.kind === "series").map(row => <option key={row.id} value={row.id}>{row.canonical_title}</option>)}
        </select></label>
        <div className="grid grid-cols-3 gap-3">{["season", "episode", "absolute"].map(name => <label className="block" key={name}>{name === "absolute" ? "Absolute no." : name === "season" ? "Season" : "Episode"}
          <input className={control} type="number" name={name} min={name === "season" ? 0 : 1}
            defaultValue={name === "season" ? original?.season_number ?? "" : name === "episode" ? original?.episode_number ?? "" : original?.absolute_number ?? ""} />
        </label>)}</div>
      </fieldset>}
    </fieldset>
    <p role="alert" className={failed ? undefined : "sr-only"}>{failed ? "Could not save. Check the fields, episode numbering and series, then retry." : ""}</p>
    <button className={button} disabled={busy}>{busy ? "Saving…" : original ? "Save changes" : media ? "Add title" : "Add playable"}</button>
    {cancel && <button type="button" className={button} disabled={busy} onClick={event => { if (event.currentTarget.form) cancel(event.currentTarget.form); }}>Cancel edit</button>}
  </form>;
}

export function Library({ connection, onPlay = () => {}, playerActive = false, searchRequest = 0 }: { connection: ApiConnection; onPlay?: (item: LocalItem) => void; playerActive?: boolean; searchRequest?: number }) {
  const [data, setData] = useState(empty);
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [notice, setNotice] = useState("");
  const summary = useRef<HTMLElement | null>(null);
  const editButton = useRef<HTMLButtonElement | null>(null);
  const focus = useFormFocus();
  const [matchError, setMatchError] = useState("");
  const matchPending = useRef(false);
  const [matching, setMatching] = useState(false);
  const [edit, setEdit] = useState<{ category: "media-items" | "playable-items"; row: CatalogRow } | null>(null);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    setLoading(true); setFailed(false);
    void Promise.all(kinds.map(kind => getCatalog(connection, kind, query, null, controller.signal))).then(pages => {
      if (active) { setData({ "media-items": pages[0], "playable-items": pages[1], "source-assets": pages[2] }); setLoading(false); }
    }).catch(() => { if (active) { setFailed(true); setLoading(false); } }).finally(() => window.clearTimeout(timeout));
    return () => { active = false; controller.abort(); };
  }, [connection, query, revision]);
  const done = (origin: HTMLElement, message = "Saved locally.") => {
    setNotice(message); setRevision(n => n + 1);
    focus({ origin, destination: () => summary.current });
  };
  const cancel = (origin: HTMLElement) => {
    setEdit(null); setNotice("Edit cancelled.");
    focus({ origin, destination: () => editButton.current?.isConnected ? editButton.current : summary.current });
  };
  const more = async (kind: CatalogKind) => {
    try {
      const page = await getCatalog(connection, kind, query, data[kind].next_cursor, AbortSignal.timeout(5000));
      setData(current => ({ ...current, [kind]: { items: [...current[kind].items, ...page.items], next_cursor: page.next_cursor } }));
    } catch { setNotice("Could not load the next page. Retry shortly."); }
  };
  return <section className="library-page" aria-labelledby="library-title">
    <div className="page-heading"><div><p className="eyebrow">CURATED BY YOU</p><h1 id="library-title">Your library<span className="greeting-dot">.</span></h1><p>Everything you watch. A little more organized.</p></div><span className="page-label"><Icon name="library" /> Local catalog</span></div>
    <LocalFiles connection={connection} parents={data["media-items"].items} onPlay={onPlay} playerActive={playerActive} searchRequest={searchRequest} />
    <details className="catalog-management"><summary ref={summary}>Manage catalog and source matches</summary>
    <p className="mt-3 text-zinc-300">Create titles and playable items offline, then confirm source matches explicitly.</p>
    <form className="mt-5 flex gap-3" onSubmit={event => { event.preventDefault(); setQuery(String(new FormData(event.currentTarget).get("query"))); }}>
      <label className="grow">Search catalog<input id="catalog-search" className={control} name="query" maxLength={200} placeholder="Find a title, episode or file…" /></label><button className={`${button} self-end`}>Search</button>
    </form>
    <p role="status" className={notice ? "mt-4 text-emerald-300" : "sr-only"}>{notice}</p>
    <p role="alert" className={matchError ? "mt-4" : "sr-only"}>{matchError}</p>
    {loading && <p role="status" className="mt-4">Loading library…</p>}
    {failed && <div role="alert" className="mt-4">Library is unavailable. <button className={button} onClick={() => setRevision(n => n + 1)}>Retry library</button></div>}
    {!loading && !failed && kinds.map(kind => <section className="mt-6 rounded-xl border border-white/15 p-5" key={kind}>
      <h2 className="text-lg font-medium">{kind === "media-items" ? "Titles" : kind === "playable-items" ? "Playable items" : "Source matches"}</h2>
      {data[kind].items.length === 0 && <p className="mt-3 text-zinc-300">No items found.</p>}
      <ul className="divide-y divide-white/10">{data[kind].items.map(row => <li className="py-4" key={row.id}>
        <p className="break-words">{row.canonical_title ?? row.display_title ?? row.title}</p>
        <p className="my-2 text-sm text-zinc-300">{row.kind ?? row.source}{row.identity_status ? ` · ${row.identity_status}` : ""}</p>
        {kind !== "source-assets" ? <button className={button} onClick={event => { editButton.current = event.currentTarget; setNotice(""); setEdit({ category: kind, row }); }}>Edit {row.canonical_title ?? row.display_title}</button>
          : <form className="flex flex-wrap gap-3" onSubmit={async event => {
            event.preventDefault();
            if (matchPending.current) return;
            const form = event.currentTarget;
            const target = String(new FormData(form).get("playable"));
            matchPending.current = true; setMatching(true); setMatchError(""); setNotice("");
            try { await confirmMatch(connection, row, target); done(form, "Source match saved locally."); }
            catch {
              setMatchError("Match was not saved. Refresh and check the current revision, then retry.");
              focus({ origin: form, destination: () => form.isConnected ? form.querySelector("select") : summary.current });
            } finally { matchPending.current = false; setMatching(false); }
          }}><label className="grow">Match {row.title} to<select className={control} name="playable" disabled={matching} required defaultValue="">
            <option value="" disabled>Choose a playable item</option>{data["playable-items"].items.map(playable => <option value={playable.id} key={playable.id}>{playable.display_title}</option>)}
          </select></label><button className={`${button} self-end`} disabled={matching}>Confirm match</button></form>}
      </li>)}</ul>
      {data[kind].next_cursor && <button className={button} onClick={() => void more(kind)}>More {kind === "media-items" ? "titles" : kind === "playable-items" ? "playables" : "sources"}</button>}
    </section>)}
    {edit ? <Editor key={edit.row.id} connection={connection} category={edit.category} original={edit.row}
      parents={data["media-items"].items} saving={() => setNotice("")} cancel={cancel}
      done={form => { setEdit(current => current === edit ? null : current); done(form); }} />
      : <><Editor key="media" connection={connection} category="media-items" original={null} parents={[]} saving={() => setNotice("")} done={done} />
        <Editor key="playable" connection={connection} category="playable-items" original={null} parents={data["media-items"].items} saving={() => setNotice("")} done={done} /></>}
    </details>
  </section>;
}
