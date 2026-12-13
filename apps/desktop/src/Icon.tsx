export type IconName = "home" | "library" | "history" | "play" | "pause" | "skip-back" | "skip-forward" | "volume" | "expand" | "collapse" | "speed" | "captions" | "connections" | "search" | "arrow" | "shield" | "folder" | "check" | "clock" | "film" | "profile";

const paths: Record<IconName, string> = {
  home: "m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z",
  profile: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a8 6 0 0 1 16 0v2",
  library: "M4 4h5v16H4zM9 4h5v16H9zM17 4l4 15-4 1-4-15",
  history: "M3 11a9 9 0 1 1 2.6 7M3 4v7h7M12 7v5l3 2",
  play: "m8 4 12 8-12 8Z",
  pause: "M9 5v14m6-14v14",
  "skip-back": "M3 10a9 9 0 1 1 2 7M3 5v5h5m2 1v5m3-5h3v5h-3z",
  "skip-forward": "M21 10a9 9 0 1 0-2 7m2-12v5h-5m-6 1v5m3-5h3v5h-3z",
  volume: "M4 9h4l5-4v14l-5-4H4Zm12 0a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10",
  expand: "M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5",
  collapse: "M4 9h5V4m11 5h-5V4M4 15h5v5m11-5h-5v5",
  speed: "M4 17a8 8 0 1 1 16 0M12 15l4-5M8 17h8",
  captions: "M3 6h18v12H3zM10 10H7v4h3m7-4h-3v4h3",
  connections: "M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0ZM12 16v5",
  search: "M20 20l-5-5M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  shield: "m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Zm-4 9 3 3 5-6",
  folder: "M3 6h7l2 3h9v11H3ZM3 6V4h7l2 2h7v3",
  check: "m5 12 4 4L19 6",
  clock: "M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0",
  film: "M3 4h18v16H3ZM7 4v16M17 4v16M3 8h4m-4 8h4M17 8h4m-4 8h4",
};

export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return <svg className={`icon ${className}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}
