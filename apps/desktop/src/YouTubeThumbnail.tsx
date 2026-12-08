import { useEffect, useRef, useState } from "react";
import { getYouTubeThumbnail, type ApiConnection } from "./api";

export function YouTubeThumbnail({ connection, videoId }: { connection: ApiConnection; videoId: string }) {
  const element = useRef<HTMLDivElement>(null);
  const [source, setSource] = useState<string | null>(null);

  useEffect(() => {
    const target = element.current;
    const request = new AbortController();
    let objectUrl: string | undefined;
    const load = () => {
      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(12000)]);
      void getYouTubeThumbnail(connection, videoId, signal).then(image => {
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
  }, [connection, videoId]);

  return <div className="youtube-thumbnail" ref={element} aria-hidden="true">
    {source && <img src={source} alt="" decoding="async" onError={() => setSource(null)} />}
  </div>;
}
