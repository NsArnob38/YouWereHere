# ADR-033 — Automatic connection for the bundled Chrome extension

**Accepted** · 2026-12-07

The user confirmed YouTube tracking works and asked to remove manual extension pairing. MediaMark can prepare the local connection for the extension shipped with its installer. Chrome on unmanaged Windows still requires the user to load the unpacked extension. Playback collection requires explicit activation and optional site permissions in the Chrome popup. [Chrome extension distribution](https://developer.chrome.com/docs/extensions/how-to/distribute)

On startup, the installed backend restores existing approval first. For a fresh setup, it calculates the unpacked extension ID from its bundled folder using Chromium’s Windows path derivation and registers only that origin. If prior connector data exists without registration, the desktop asks for explicit restoration because an older version could have disconnected the extension. The bundle retains its path-based ID so an existing Chrome registration can keep its permissions on upgrade. Another unpacked copy can still be explicitly approved on the desktop. [Chromium ID derivation](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/components/crx_file/id_util.cc)

This prepares a local, write-only capability. The extension records explicit opt-in in Chrome profile storage and can restore its observer on browser startup while the requested permissions still exist. The popup reports off, waiting or connected based on observer registration and native discovery. Discovery status returns only a Boolean to the trusted popup. Desktop disconnect disables the writer, closes its open sessions and leaves an explicit local revocation marker. The marker prevents default enrollment on restart until the user restores access.

Verification uses isolated databases, a disposable Chromium profile and the read-only installer payload. The browser fixture checks Chrome’s real unpacked ID against the backend calculation and substitutes the native host response.

## Reloads with open YouTube tabs

When Chrome invalidates an old extension context, its observer retires locally, cancels listeners and sampling, and discards queued observations for that context. The replacement context reattaches to open YouTube tabs once per Chrome extension session when stored consent and permissions allow it. Tests use Chrome’s actual extension reload button with a watch tab left open and verify the replacement saves progress on the same document.
