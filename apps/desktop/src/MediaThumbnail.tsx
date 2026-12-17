import { useEffect, useRef, useState } from "react";
import { getEpisodeCover, getYouTubeThumbnail, type ApiConnection } from "./api";

export function MediaThumbnail({ connection, identity, kind }: {
  connection: ApiConnection; identity: string; kind: "youtube" | "episode";
}) {
  const element = useRef<HTMLSpanElement>(null);
  const [source, setSource] = useState<string | null>(null);

  useEffect(() => {
    const target = element.current;
    const request = new AbortController();
    let objectUrl: string | undefined;
    const load = () => {
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(12000)]);
      const fetchImage = kind === "episode" ? getEpisodeCover : getYouTubeThumbnail;
      void fetchImage(connection, identity, signal).then(image => {
        if (image && !signal.aborted) {
          objectUrl = URL.createObjectURL(image);
          setSource(objectUrl);
        }
      }).catch(() => {});
    };
    let observer: IntersectionObserver | undefined;
    if (target && "IntersectionObserver" in window) {
      observer = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting)) {
          observer?.disconnect();
          load();
        }
      }, { rootMargin: "96px" });
      observer.observe(target);
    } else {
      load();
    }
    return () => {
      observer?.disconnect();
      request.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [connection, identity, kind]);

  return <span className={`youtube-thumbnail${kind === "episode" ? " episode-cover" : ""}`} ref={element} aria-hidden="true">
    {source && <img src={source} alt="" decoding="async" onError={() => setSource(null)} />}
  </span>;
}
