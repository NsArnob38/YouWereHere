# ADR-044 Desktop Profile Taste Wall

The Windows Profile overview shows a read-only summary of recent local and YouTube activity on this device. Overview shelves count distinct history items within the latest 50 entries per source, using evidence of playback. Catalog series group by canonical ID. Unmatched episodic files group by the existing History filename and folder rules. Cards display labels and counts without playback actions.

The opt-in YouTube extension can attach a channel handle or confirmed owner display name and a reported category to an acknowledged watch-page observation. The observer checks the active watch container, verifies the visible title or current page metadata, and reads only links in its owner area. A bounded paused sample can add late metadata at the same position. Categories require a matching page metadata URL. The scoped writer sends optional headers alongside the existing event body. The service updates source labels atomically with newly accepted events, preserves retry idempotence and stores labels independently of raw events. Revision `0002` adds nullable local fields. Legacy history starts with empty fields. No new cloud calls or browser permissions are required.

The YouTube categories tab classifies all locally recorded YouTube videos in one read-only view. The authenticated history endpoint pages through distinct video IDs and retains the latest available metadata across sessions and connector instances. Topic bars use the full distinct-video result as their denominator. Each group expands into persisted titles, newest first, and the tab can be refreshed after new activity.

The extension uses genre and a matching video's player data, and can save up to 160 characters of description locally under revision `0003`. It makes no additional network request. Distinctive title evidence takes precedence over broad provider categories. Description evidence can resolve ambiguous topics, and explicit gaming terms in channel handles can support otherwise unclassified videos. Weak or unresolved evidence is shown as Uncategorized. Estimates are display-only and also apply to existing saved rows.

Documentary format and conspiracy or mystery subject are independent of the main topic. Each video contributes to one main topic. The adjacent breakdowns group documentaries by subject and mystery videos by theme, with a fact-check count when the available text supports it.

The channel shelf displays at most three channels, ranked by distinct watched videos in the recent YouTube sample. Equal counts use the newest observed video for each channel.

Profile offers access to account management. The wall reflects the device's playback history independently of the active account session. Cross-device profile linking requires a separate sync integration.

The user selected the Taste Mosaic layout. It emphasizes two large show tiles, with channel tiles and video-type counts in a secondary column. Narrow windows stack the three shelves. Local landscape artwork is a decorative treatment shared by show tiles. It does not represent the tracked media.

The built-in image generator produced the wide mountain ridge with coral dusk light and dark plum shadows for the labels. The offline backdrop is [mosaic-landscape.webp](../../apps/desktop/public/profile/mosaic-landscape.webp).
