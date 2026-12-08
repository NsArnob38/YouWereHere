# ADR-034 — Thumbnails for saved YouTube videos

**Accepted** · 2026-12-07

History and Saved progress show YouTube thumbnail images next to bookmarks. Each request uses the saved YouTube video ID. Older records already provide that ID. No changes to playback events, progress projections or the database schema are required.

The desktop fetches thumbnails for visible cards through an authenticated loopback GET with the media read scope. The service only accepts validated video IDs that have a recorded YouTube session. Cache misses request the medium JPEG from YouTube’s fixed thumbnail CDN without cookies, referrers, redirects or API credentials. The request goes out when a saved card is viewed, so the CDN receives the video ID and normal connection information. [YouTube thumbnail URL format](https://developers.google.com/youtube/data/getting-started)

The service stores JPEGs atomically in a marked cache under the application data directory. Limits apply to concurrent downloads, response size and the number of stored images. Cards keep their local artwork if the image is unavailable, and cached images are available offline. The UI uses short-lived object URLs for authenticated image bytes.

Chrome continues to store explicit tracking consent in the browser profile under ADR-033. The popup reuses an existing host grant and requests Chrome access only when it is missing. Browser permission changes trigger observer reconciliation. MediaMark records regular YouTube watch pages while the local service runs.
