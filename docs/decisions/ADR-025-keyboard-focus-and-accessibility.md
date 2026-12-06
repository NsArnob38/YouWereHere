# ADR-025: Explicit focus destinations and scoped accessibility evidence

Date: 2026-11-26. Accepted for B-044e / NFR-006. Extends ADR-015/021; preserves ADR-018/022 playback lifetime and privacy boundaries.

## Findings and decision

Show cards and the Back control unmount during navigation, leaving keyboard focus without a destination. Search cannot reach the shelf input while show details are open. The collapsed advanced catalog has an unnecessary autofocus attribute. Player shortcuts handle events retargeted from native video controls. Enabled form/control borders are too faint against their dark surroundings. Very long titles and import actions need bounded narrow layouts.

Give explicit page navigation a programmatically focusable main heading. Keep initial startup free of automatic page-focus changes. Search issues an explicit request token within a mounted Library so it can return from details without remounting or discarding catalog form state; normal navigation cancels stale search intent. Opening a show focuses its detail heading, Back focuses the shelf search, and background polling never re-applies focus. Opening/switching an in-app player focuses its existing keyboard region; an acknowledged close returns focus to the current page heading. Focus does not start playback, bypass metadata restoration or acknowledge pending saves.

Search intent also belongs to the exact in-memory API connection that received it. Reconnection must not replay old focus intent into a remounted Library, even when endpoint/token values happen to match in a synthetic fixture. Test a failed readiness check followed by restoration while the user focuses navigation; the focused control must stay put.

Keep shortcuts confined to the player region. Native video controls, editable content, form controls, modified or already-handled key events retain their own keys. Do not add another volume control or global handler. Use a solid control border and an unclipped navigation focus ring. Wrap headings/import actions at narrow widths and clamp the decorative/card title copy while keeping the full accessible button name and full detail heading. Give the decorative hero watermark its own dark backing.

## Validation boundary

Use synthetic fixtures for keyboard-only browser navigation, focus ownership, 320px reflow and 200% CSS zoom. Verify player focus/save/close alongside the existing generated-media real-API regression. Measure browser-resolved text colors over solid/alpha ancestor backgrounds against 4.5:1, and control boundary or fill against the surrounding background against 3:1. Disclose skipped gradients, sibling artwork, opacity contexts and native shadow controls; a scoped checker and screenshot review are not full WCAG certification or assistive-technology/native WebView2 acceptance.

No schema, event, reduction, consent, connector, capability or runtime dependency changes. Release through the stable v0.3.5 installer, preserving identity/data/vault namespaces. Native screen-reader/controls/visual, installed upgrade/clean-machine, cold-history and remote-CI gates remain separate. See [B-044e evidence](../planning/B044_ACCESSIBILITY_REPORT.md).
