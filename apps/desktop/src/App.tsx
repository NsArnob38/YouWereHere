import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { CloudAccount } from "./CloudAccount";
import { LocalServiceStatus } from "./LocalServiceStatus";
import type { ApiConnection } from "./api";
import { Dashboard } from "./Dashboard";
import { Library } from "./Library";
import { Connections } from "./Connections";
import { TasteWall } from "./TasteWall";
import { Icon, type IconName } from "./Icon";
import { LocalPlayerHost } from "./NativeLocalPlayer";
import type { LocalItem } from "./localMedia";

type Page = "home" | "library" | "history" | "progress" | "connections" | "profile";
const navigation: { page: Page; label: string; icon: IconName }[] = [
  { page: "home", label: "Home", icon: "home" },
  { page: "library", label: "Library", icon: "library" },
  { page: "progress", label: "Saved progress", icon: "play" },
  { page: "history", label: "History", icon: "history" },
  { page: "connections", label: "Connections", icon: "connections" },
  { page: "profile", label: "Profile", icon: "profile" },
];

export function App() {
  const [connection, setConnection] = useState<ApiConnection | null>(null);
  const [entered, setEntered] = useState(false);
  const hasEntered = useRef(false);
  const [page, setPage] = useState<Page>("home");
  const [playing, setPlaying] = useState<LocalItem | null>(null);
  const [searchRequest, setSearchRequest] = useState(0);
  const searchOwner = useRef<ApiConnection | null>(null);
  const main = useRef<HTMLElement>(null), focusPage = useRef(false), previousPlayer = useRef(playing), previousPage = useRef<Page | null>(null);
  const focusHeading = () => {
    const heading = main.current?.querySelector("h1");
    if (heading) { heading.tabIndex = -1; heading.focus(); }
    else main.current?.focus();
  };
  useLayoutEffect(() => {
    if (page !== previousPage.current) { window.scrollTo(0, 0); previousPage.current = page; }
    if (focusPage.current || (previousPlayer.current && !playing)) { focusHeading(); focusPage.current = false; }
    previousPlayer.current = playing;
  }, [entered, page, playing]);
  const enter = useCallback(() => {
    hasEntered.current = true;
    focusPage.current = true;
    window.scrollTo(0, 0);
    setEntered(true);
  }, []);
  const navigate = (next: Page) => { setSearchRequest(0); if (next === page) { window.scrollTo(0, 0); focusHeading(); } else { focusPage.current = true; setPage(next); } };
  const openLibrary = () => { searchOwner.current = connection; focusPage.current = !connection; setPage("library"); setSearchRequest(n => n + 1); };
  const playFromHistory = (item: LocalItem) => {
    window.scrollTo(0, 0);
    setPlaying(current => current ?? item);
  };
  const service = <LocalServiceStatus compact onConnection={setConnection} />;
  if (!entered) return <CloudAccount connection={connection} enter={enter} service={service} returning={hasEntered.current} />;
  return <div className="app-shell">
    <a href="#main-content" className="skip-link">Skip to content</a>
    <aside className="sidebar">
      <a className="brand" href="#main-content" onClick={event => { event.preventDefault(); navigate("home"); }} aria-label="MediaMark home">
        <span className="brand-symbol">M<span /></span><span>MediaMark<span className="brand-caption">YOUR MEDIA, REMEMBERED</span></span>
      </a>
      <p className="nav-caption">YOUR SPACE</p>
      <nav aria-label="Main navigation">{navigation.map(item => <button key={item.page} className={`nav-item${page === item.page ? " active" : ""}`}
        aria-current={page === item.page ? "page" : undefined} onClick={() => navigate(item.page)}><Icon name={item.icon} /><span>{item.label}</span>{page === item.page && <span className="nav-active-mark" />}</button>)}</nav>
      <div className="sidebar-note"><span className="local-icon"><Icon name="shield" /></span><strong>A little more personal.</strong><p>Your library lives here.<br />On this device. In your hands.</p><span className="local-label"><i /> Local-first</span></div>
      <div className="sidebar-footer"><span className="profile-avatar">M</span><span>My space<small>Personal library</small></span><Icon name="shield" /></div>
    </aside>
    <div className="workspace">
      <header className="topbar"><div className="breadcrumb">My space <span>/</span> <strong>{navigation.find(item => item.page === page)?.label}</strong></div>
        <div className="topbar-actions">{service}<span className="topbar-divider" /><button className="icon-button" aria-label="Search library" onClick={openLibrary}><Icon name="search" /></button><button type="button" className="profile-avatar small" aria-label="Open profile" onClick={() => navigate("profile")}>M</button></div>
      </header>
      <main ref={main} id="main-content" className="main-content" tabIndex={-1}>
        {playing && connection && <LocalPlayerHost key={playing.id} connection={connection} item={playing} done={() => setPlaying(null)} onSelect={setPlaying} />}
        {page === "library" ? connection ? <Library connection={connection} onPlay={setPlaying} playerActive={playing !== null} searchRequest={connection === searchOwner.current ? searchRequest : 0} /> : <ServicePlaceholder />
          : page === "connections" ? connection ? <Connections connection={connection} /> : <ServicePlaceholder />
          : page === "profile" ? <TasteWall connection={connection} playerActive={playing !== null}
            manageAccount={() => { window.scrollTo(0, 0); setEntered(false); }} />
            : <Dashboard key={page} connection={connection} view={page === "history" ? "history" : page === "progress" ? "progress" : "home"} onLibrary={openLibrary} onConnections={() => navigate("connections")} onPlay={playFromHistory} playerActive={playing !== null} />}
        <footer className="workspace-footer"><span>Made for your next chapter.</span><span><Icon name="shield" /> Stored on this device</span></footer>
      </main>
    </div>
  </div>;
}

function ServicePlaceholder() {
  return <div className="empty-state"><Icon name="connections" /><h1>Your space is getting ready</h1><p>Open MediaMark with its local service ready to access your saved library and connections.</p></div>;
}
