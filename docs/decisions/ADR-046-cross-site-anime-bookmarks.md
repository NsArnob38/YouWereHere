# ADR-046 Cross-site anime bookmarks

Proposed on 2026-12-15 for the Windows application and its browser extension.

## Episode identity and progress

The bookmark belongs to a confirmed catalog episode on the local device. It records a position and duration as observed on its last applicable source. A series title alone is insufficient to link two pages. Each supported site supplies a stable source identity. Reuse the existing source-to-playable match, its revision checks, and the per-playable progress projection. Keep new sources separate until their episode identity can be confirmed. Provide a manual match for differences such as alternate titles, season numbering, absolute numbering, or specials.

Saving progress should work with the same local database if the source becomes unavailable. The user opens an episode on another supported site and can confirm that it is the same episode. Offer the prior source and timestamp before recording a fresh starting position. Use a seek action only on explicit request when the adapter can identify and seek the episode player. If the runtime or cut differs, show the saved time as a reference and let the user choose where to continue. Retain ordinary backwards seek and rewatch behavior once playback is underway.

## Tracking and transport

The later request for same-site resume extends the initial storage decision below. Extension 0.3.17 supplies the approved top-level page's bounded plain path as optional checkpoint metadata. Store the HTTPS address locally in the existing source_url column in the intake transaction. Exclude query strings, fragments, embedded player URLs and streams. Recover a legacy slug only when recomputing the original site, path and label hash produces the exact stored digest.

An explicit desktop action opens Brave or the default browser with the saved milliseconds in a #mediamark fragment. The destination page can read that fragment. The extension uses the parent tab's fragment for an approved embedded player. On playback it seeks once, checks the position before recording, and clears the marker on the page. Sites can require a play gesture. Pages requiring query parameters or nonstandard players may need manual navigation.

Start with a generic observer in the existing Chrome extension. The user enables one HTTPS site at a time. The extension requests access to that exact host, registers a top-frame observer, and saves an episode label and timing when a single large, visible HTML5 player is playing and the page has an explicit episode marker. Short previews, ambiguous players, and initial paused states are outside this first slice. Site-specific strategies can refine identity and player selection when fixtures demonstrate the need. The extension stores an origin-bound bookmark key, label, and timing locally in Chrome. It does not store the watch URL, query, or stream URL.

The Chrome worker checks the sender frame, approved HTTPS host, and site opt-in before publishing a checkpoint. The existing approved native discovery channel supplies a separate episode credential. The loopback endpoint validates the extension origin, credential, connector identity, source, episode label, and timing before passing the checkpoint to playback intake. It stores the host and hashed episode key as source identity. The checkpoint updates position without contributing inferred watched time or completion. New checkpoints still save in Chrome when the desktop is unavailable.

## First acceptance slice

1. On the first site, play, seek, and pause an episode. Confirm its bookmark survives a MediaMark restart.
2. Open the same episode on the second site and confirm the match. Verify that the initial player state leaves the carried bookmark available.
3. Resume or manually continue near the saved timestamp. Seek backward and verify that one episode bookmark now reflects the new position. Try an adjacent episode and an ambiguous listing to verify they stay separate.
4. Verify permissions and revocation per site, and check that existing YouTube and local playback still work. Use synthetic pages for reproducible coverage and real approved pages for adapter acceptance.

The popup shows whether its latest capture reached the desktop. Windows History includes an Anime websites filter. Users can link sources using the existing catalog confirmation workflow. Confirmed browser and VLC observations use one bookmark and one All activity entry for that episode. Automatic episode matching, carrying the saved position into another player, and live-site acceptance remain open.

Chrome restores approved episode observers on startup and reattaches them to tabs that are already open. A completed navigation can restore a missing registration without opening the popup. The navigation fallback checks both the stored opt-in and current host permission before attaching. The same fallback applies to the YouTube observer. [Chrome tab events](https://developer.chrome.com/docs/extensions/reference/api/tabs#event-onUpdated) · [Content script persistence](https://developer.chrome.com/docs/extensions/reference/api/scripting#type-RegisteredContentScript)

Episode capture also runs within an approved site's embedded frames. A same-origin player can use the parent episode's title. When the popup identifies a single visible player on a different HTTPS origin, the user can grant that player host separately. Cross-origin checkpoints require an approved top-level site, the saved player host, and a match to the episode label derived from the top-level tab title or episode path. Bookmarks use the parent site's identity.

After a successful checkpoint the extension can read the approved episode page’s cover metadata. It fetches the image from that site’s HTTPS origin without credentials, a referrer, or redirects and encodes a small JPEG. The episode writer can attach it to an existing anime source asset belonging to its connector. MediaMark stores the JPEG in a size-bounded local cache and serves it to the desktop with the media read scope. History and Saved progress use their existing artwork when a cover is unavailable. The image transfer uses no new site grant and does not change playback events or the database schema.

Anime websites History groups loaded entries by show and uses one poster per show. Confirmed series IDs take precedence. Unmatched entries with explicit episode numbering use the normalized show title for display grouping. Seasons and episodes sort numerically, and shows with absolute numbering get an Episodes section. Pagination can add episodes to a show already on screen. Display grouping leaves the saved episode identities and bookmarks intact.

History recognizes Animepahe's `Watch … | Animepahe` page title wrapper on rows from that host. The existing episode parser uses the unwrapped show name to group those saved entries with the same show from other hosts. Confirmed series names still take precedence.

Embedded player discovery uses the frame's rendered size, including a player outside the current viewport. The popup asks for a separate host grant when it identifies one dominant cross-origin frame. Initial top-page injection runs independently of the best-effort frame injection, and a frame that was denied context can be initialized again after approval.

Blogger can open a second playback frame after the viewer presses play. When an approved Blogger frame detects the rendered `youtube.googleapis.com` player, the popup can request that exact host for the approved episode site. The worker checks the linked Blogger host and both host grants before accepting inner-frame samples. Inner-frame observations use the outer episode site's bookmark identity. No generic nested-host permission or media URL is stored.

Extension 0.3.16 generalizes discovery to approved HTTPS episode pages. Each accessible layer reports the origin of a dominant child frame. Discovery stops at ambiguous sizes, repeated origins, or six cross-origin levels. A new host requires an explicit grant. Up to 32 player paths per site can coexist, including alternate servers. The worker imports the previous single-player and Blogger grants, checks the actual ancestor origins and current permissions on each sample, and removes the site's links when tracking stops. Title fallbacks include a visible heading, Open Graph title and an explicit episode slug. Browser-side display cleanup runs after computing the established source key.

Extension 0.3.18 retains the launch target in the top document for the original path and query. Approved embedded players can recover it after fragment removal. Before recording, require a stable seek for at least 1.5 seconds. Retry up to six times at least a second apart. When restoration fails, preserve the bookmark and allow ordinary tracking on a fresh visit without the resume fragment.

Extension 0.3.19 uses an unambiguous episode marker in the approved top page path to correct stale episode numbers before hashing the label. Keep title spelling and site suffixes for compatibility. Bind samples to the playback path, including reused embedded players, and discard samples when that path has changed. No historical events are rewritten.

Extension 0.3.20 scopes popup confirmation to a local digest of the approved host and pathname. Older rows without this digest remain in history. A paused seek can establish a checkpoint before playing. Save current position explicitly requests a positive sample from an observed player, retaining host, frame, route and pending resume checks. Browser storage and desktop acknowledgement remain distinct.

Extension 0.3.21 supersedes the manual save action. After opt-in, use playback checkpoints every five seconds and observe pause, seek and end events. Attempt a final checkpoint on visibility loss or page hide. Browser shutdown can interrupt delivery. Never capture a pre-consent paused position simply because an observer attached.

Extension 0.3.22 adds optional automatic player access. The popup requests all HTTPS hosts and the loopback writer in a browser gesture. Store explicit consent separately from browser permissions and require both. Only enabled episode sites trigger automatic player discovery. Inject into their tab when a visible player frame changes. For embedded samples, recheck the dominant frame chain up to six origins. Refuse ambiguous frames, cycles, excluded hosts and unapproved sites. Never persist discovered paths as manual approvals. Disabling the option removes the broad grant and restores individual approval checks. YouTube remains separately enabled.
