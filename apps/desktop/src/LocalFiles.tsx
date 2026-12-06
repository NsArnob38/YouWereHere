import { useRef, useState } from "react";
import { LocalApiError, type ApiConnection, type CatalogRow } from "./api";
import { chooseFolder, chooseMedia, importLocal, planImports, type ImportEntry, type LocalItem } from "./localMedia";
import { sortImports } from "./filenameParser";
import { LibraryBrowser } from "./LibraryBrowser";
import { Icon } from "./Icon";
import { useFormFocus } from "./formFeedback";

const errors: Record<string, string> = {
  local_file_missing: "A selected file was moved or deleted. Choose its current location.",
  local_file_unavailable: "A selected file cannot be read. Check its drive and permissions.",
  local_path_unavailable: "Choose regular local media files. Network paths and links are not supported.",
  unsupported_media_file: "Choose a supported media file extension.",
  local_identity_conflict: "This file has conflicting existing matches. Review its source matches first.",
  duplicate_import_file: "Choose each file only once.",
  import_conflict: "Those episode numbers already exist. Choose a different season/first episode or edit the existing catalog.",
  import_batch_too_large: "This selection is too large. Add fewer files at a time.",
  ambiguous_series: "More than one series has this name. Use manual numbering and choose the existing series.",
  vlc_connection_required: "Enable VLC in Connections before opening a file there.",
};
const guidance = (error: unknown, fallback: string) => error instanceof LocalApiError ? errors[error.code] ?? fallback : fallback;

export function LocalFiles({ connection, parents, onPlay, playerActive, searchRequest = 0 }: {
  connection: ApiConnection; parents: CatalogRow[]; onPlay: (item: LocalItem) => void; playerActive: boolean; searchRequest?: number;
}) {
  const [entries, setEntries] = useState<ImportEntry[]>([]);
  const [kind, setKind] = useState("detected");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const picker = useRef<HTMLButtonElement | null>(null);
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  const focus = useFormFocus();
  const returnToPicker = (origin: HTMLElement) => focus({ origin, destination: () => picker.current });
  const pick = async (origin: HTMLButtonElement, folder: boolean) => {
    setBusy(true); setMessage(""); setError("");
    try {
      const result = folder ? await chooseFolder() : { entries: await chooseMedia(), skipped: 0, truncated: false };
      const { entries: selected, skipped, truncated } = result;
      const limits = (skipped ? " " + skipped + " inaccessible or linked entries skipped." : "") +
        (truncated ? " Folder limit reached. Select a smaller subfolder for remaining files." : "");
      if (!selected.length) {
        setMessage(folder ? "No supported files selected." + limits : "File selection cancelled.");
        focus({ origin, destination: () => origin });
        return;
      }
      picker.current = origin;
      setEntries(selected); setKind("detected");
      setMessage(selected.length + (selected.length === 1 ? " media file selected." : " media files selected.") + limits);
      focus({ origin, destination: () => reviewHeading.current });
    } catch {
      setError(folder ? "The folder could not be read. Choose a regular local folder in the desktop app." :
        "The file picker could not open. Use the installed desktop app and try again.");
      focus({ origin, destination: () => origin });
    } finally { setBusy(false); }
  };
  const cancelReview = (origin: HTMLElement) => {
    setEntries([]); setError(""); setMessage("Import review cancelled.");
    returnToPicker(origin);
  };
  return <section className="import-panel" aria-labelledby="local-files-heading">
    <div className="section-heading"><div><Icon name="folder" /><h2 id="local-files-heading">Build your library</h2></div>
      <button className="primary-button" disabled={busy} onClick={event => void pick(event.currentTarget, false)}>Add local files</button>
      <button disabled={busy} onClick={event => void pick(event.currentTarget, true)}>Add folder</button></div>
    <p>Import references to your movies and episodes. Files stay in their original folders. MediaMark and VLC share the latest saved position for the same file.</p>
    <p role="status" className={message ? undefined : "sr-only"}>{message}</p>
    <p role="alert" className={error ? undefined : "sr-only"}>{error}</p>
    {entries.length > 0 && <form className="import-review" aria-labelledby="import-review-title" onSubmit={async event => {
      event.preventDefault(); setBusy(true); setMessage(""); setError("");
      const form = event.currentTarget;
      const data = new FormData(form);
      let added = 0;
      try {
        const series = String(data.get("series") ?? "");
        const reviewed = kind === "detected" ? entries : entries.map((entry, index) => ({ ...entry, kind: kind as "movie" | "episode",
          season: Number(data.get("season")), episode_number: Number(data.get("first_episode")) + index,
          series_title: String(data.get("series_title") ?? ""), series_id: series || undefined }));
        for (const batch of planImports(reviewed)) {
          await importLocal(connection, batch);
          const paths = new Set(batch.files.map(file => file.path)); added += paths.size;
          setEntries(current => current.filter(entry => !paths.has(entry.path))); setRevision(n => n + 1);
        }
        setEntries([]); setRevision(n => n + 1);
        setMessage(added + (added === 1 ? " file added locally." : " files added locally."));
        returnToPicker(form);
      } catch (failure) {
        const count = added + (added === 1 ? " file added." : " files added.");
        setError(count + " Remaining files are still in review. " +
          guidance(failure, "Check the titles, series and episode numbering, then retry."));
        focus({ origin: form, destination: () => reviewHeading.current });
      }
      finally { setBusy(false); }
    }}>
      <h3 id="import-review-title" ref={reviewHeading} tabIndex={-1}>Review selected files</h3>
      <label>Import as<select disabled={busy} value={kind} onChange={event => setKind(event.target.value)}><option value="detected">Detect from filenames (review below)</option><option value="movie">Movies</option><option value="episode">TV / show episodes — manual numbering</option></select></label>
      {kind === "episode" && <div className="import-series"><label>Existing series<select name="series" disabled={busy}><option value="">Create a new series below</option>{parents.filter(row => row.kind === "series").map(row => <option key={row.id} value={row.id}>{row.canonical_title}</option>)}</select></label>
        <label>New series name<input name="series_title" disabled={busy} maxLength={256} /></label><label>Season<input name="season" disabled={busy} type="number" min={0} max={9999} defaultValue={1} required /></label><label>First episode<input name="first_episode" disabled={busy} type="number" min={1} max={999999} defaultValue={1} required /></label></div>}
      <p>Review the suggestions before adding. Quality and release tags are removed from library names; original files are never renamed. Unrecognized names need your review.</p>
      <button type="button" disabled={busy} onClick={() => setEntries(sortImports(entries))}>Sort by show, season and episode</button>
      <fieldset disabled={busy} className="import-fields">
      <ol className="import-entries">{entries.map((entry, index) => <li key={entry.path}><label>Title {index + 1}<input value={entry.title} required maxLength={256} onChange={event => setEntries(current => current.map((value, at) => at === index ? { ...value, title: event.target.value } : value))} /></label>
        {kind === "detected" && <><p>{entry.warning}</p><label>Type {index + 1}<select value={entry.kind} onChange={event => setEntries(current => current.map((value, at) => at === index ? { ...value, kind: event.target.value as "movie" | "episode" } : value))}><option value="movie">Movie</option><option value="episode">Episode</option></select></label>
          {entry.kind === "episode" && <div className="import-series"><label>Show {index + 1}<input required maxLength={256} value={entry.series_title} onChange={event => setEntries(current => current.map((value, at) => at === index ? { ...value, series_title: event.target.value } : value))} /></label>
            <label>Season {index + 1}<input required type="number" min={0} max={9999} value={entry.season} onChange={event => setEntries(current => current.map((value, at) => at === index ? { ...value, season: Number(event.target.value) } : value))} /></label>
            <label>Episode {index + 1}<input required type="number" min={1} max={999999} value={entry.episode_number} onChange={event => setEntries(current => current.map((value, at) => at === index ? { ...value, episode_number: Number(event.target.value) } : value))} /></label></div>}</>}
        <small>{entry.path}</small><div><button type="button" disabled={busy || index === 0} aria-label={`Move file ${index + 1} up`} onClick={() => setEntries(current => { const copy = [...current]; [copy[index - 1], copy[index]] = [copy[index], copy[index - 1]]; return copy; })}>↑</button><button type="button" disabled={busy} onClick={event => {
          if (entries.length === 1) cancelReview(event.currentTarget);
          else {
            setEntries(current => current.filter((_, at) => at !== index));
            focus({ origin: event.currentTarget, destination: () => reviewHeading.current });
          }
        }}>Remove</button></div></li>)}</ol>
      </fieldset>
      <button disabled={busy}>{busy ? "Adding…" : "Add selected files"}</button><button type="button" disabled={busy} onClick={event => cancelReview(event.currentTarget)}>Cancel import</button>
    </form>}
    {(message || error) && <button onClick={() => setRevision(n => n + 1)}>Refresh files</button>}
    <LibraryBrowser connection={connection} revision={revision} onPlay={onPlay} playerActive={playerActive} searchRequest={searchRequest} />
  </section>;
}
