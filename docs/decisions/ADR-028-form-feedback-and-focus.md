# ADR-028: Form feedback and focus

Accepted 2026-11-27 for B-044f and NFR-006. Extends ADR-025.

An acknowledged import reports its count and returns focus to its originating picker. Opening a review focuses its heading. An empty picker result preserves existing edits. The current native folder result represents both cancellation and an empty selection, so the UI says “No supported files selected.” A partial failure reports the acknowledged count, retains the remaining rows and returns focus to review. Cancelling review returns to the picker.

Successful catalog writes focus the stable catalog disclosure during list refresh. Cancelling an edit returns to its opening button, with the disclosure as fallback. A failed save retains its fields and returns to its title field. Each successful create resets its own form.

VLC commands announce their acknowledged result separately from polled connector state. Successful commands focus the VLC section. Failed setup focuses the cleared password field when available. Other failures return to the action if it still exists. Consent, authentication and polling continue to follow ADR-014.

Form actions request focus after rendering. Focus can move if it remains in the originating control or form, or if the browser dropped it to the body. Another focused control takes precedence. Success and error messages have dedicated live regions. Synthetic browser and component coverage verify DOM behavior. Native picker and screen reader behavior require installed acceptance.
