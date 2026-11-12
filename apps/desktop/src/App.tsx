import { useEffect, useState } from "react";
import { LocalServiceStatus } from "./LocalServiceStatus";
import type { ApiConnection } from "./api";
import { Dashboard } from "./Dashboard";
import { Library } from "./Library";
import { Connections } from "./Connections";
import { Icon, type IconName } from "./Icon";
import { LocalPlayer } from "./LocalPlayer";
import type { LocalItem } from "./localMedia";

type Page = "home" | "library" | "history" | "progress" | "connections";
const navigation: { page: Page; label: string; icon: IconName }[] = [
  { page: "home", label: "Home", icon: "home" },
  { page: "library", label: "Library", icon: "library" },
  { page: "progress", label: "Saved progress", icon: "play" },
  { page: "history", label: "History", icon: "history" },
  { page: "connections", label: "Connections", icon: "connections" },
];

export function App() {
  const [connection, setConnection] = useState<ApiConnection | null>(null);
  const [page, setPage] = useState<Page>("home");
  const [playing, setPlaying] = useState<LocalItem | null>(null);
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  const openLibrary = () => { setPage("library"); requestAnimationFrame(() => document.getElementById("library-search")?.focus()); };
  return <div className="app-shell">
    <a href="#main-content" className="skip-link">Skip to content</a>
    <aside className="sidebar">
      <a className="brand" href="#main-content" onClick={() => setPage("home")} aria-label="MediaMark home">
        <span className="brand-symbol">M<span /></span><span>MediaMark<span className="brand-caption">YOUR MEDIA, REMEMBERED</span></span>
      </a>
      <p className="nav-caption">YOUR SPACE</p>
      <nav aria-label="Main navigation">{navigation.map(item => <button key={item.page} className={`nav-item${page === item.page ? " active" : ""}`}
        aria-current={page === item.page ? "page" : undefined} onClick={() => setPage(item.page)}><Icon name={item.icon} /><span>{item.label}</span>{page === item.page && <span className="nav-active-mark" />}</button>)}</nav>
      <div className="sidebar-note"><span className="local-icon"><Icon name="shield" /></span><strong>A little more personal.</strong><p>Your library lives here.<br />On this device. In your hands.</p><span className="local-label"><i /> Local-first</span></div>
      <div className="sidebar-footer"><span className="profile-avatar">M</span><span>My space<small>Personal library</small></span><Icon name="shield" /></div>
    </aside>
    <div className="workspace">
      <header className="topbar"><div className="breadcrumb">My space <span>/</span> <strong>{navigation.find(item => item.page === page)?.label}</strong></div>
        <div className="topbar-actions"><LocalServiceStatus compact onConnection={setConnection} /><span className="topbar-divider" /><button className="icon-button" aria-label="Search library" onClick={openLibrary}><Icon name="search" /></button><span className="profile-avatar small" aria-hidden="true">M</span></div>
      </header>
      <main id="main-content" className="main-content" tabIndex={-1}>
        {playing && connection && <LocalPlayer key={playing.id} connection={connection} item={playing} done={() => setPlaying(null)} onSelect={setPlaying} />}
        {page === "library" ? connection ? <Library connection={connection} onPlay={setPlaying} playerActive={playing !== null} /> : <ServicePlaceholder />
          : page === "connections" ? connection ? <Connections connection={connection} /> : <ServicePlaceholder />
            : <Dashboard key={page} connection={connection} view={page === "history" ? "history" : page === "progress" ? "progress" : "home"} onLibrary={openLibrary} onConnections={() => setPage("connections")} />}
        <footer className="workspace-footer"><span>Made for your next chapter.</span><span><Icon name="shield" /> Stored on this device</span></footer>
      </main>
    </div>
  </div>;
}

function ServicePlaceholder() {
  return <div className="empty-state"><Icon name="connections" /><h1>Your space is getting ready</h1><p>Open MediaMark with its local service ready to access your saved library and connections.</p></div>;
}
