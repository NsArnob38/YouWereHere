# B-048: Audio controls and missing-sound investigation

2026-10-30, v0.2.2. User reports MediaMark silence while the same file has audio in VLC. Codec unknown. **The user's silent-file incident is still open pending native evidence; no codec fix is claimed.**

Inspection found no production forced-mute setting. Earlier browser tests forced mute and used a zero-filled WAV, which established position/progress only. That evidence was insufficient for sound. Computer-use initialization succeeded but `list_apps` failed because the native pipe was unavailable (`os error 2`); the running user app/mixer could not be inspected. No UI, mixer, preferences, media or database was changed through that attempt.

## Changes

- Separate `PlayerAudio` provides visible volume/mute controls synchronized with the actual video element, including native control changes. Explicit Unmute restores 75% if the element was at zero, without repeatedly overriding user volume choices.
- User-triggered Test sound emits a short, low-gain synthesized tone through the WebView's output. It does not play/seek/import media, record progress, read private file contents or change Windows settings. Guidance distinguishes silent application output from file-specific audio incompatibility, without claiming a diagnosis.
- Browser fixture now contains real nonzero PCM, plays unmuted, measures decoded audio with an analyser and tests mute/unmute. This establishes a browser audio path, not native sound hardware or support for the user's codec/container.

## Next evidence needed

After updating the same installer, open the file, check the volume/Unmute control and click Test sound. Report whether the tone is audible and whether the file is audible after unmuting. If the tone is silent, investigate the app's Windows mixer/output. If the tone works and only media audio is absent, identify the file's audio stream and implement/test the required codec/engine change. VLC remains the working explicit handoff. Do not close this incident based on mock/browser results.

Final test/package results follow after execution.

## Verification

PASS: 58 frontend unit tests, four browser scenarios (including unmuted nonzero decoded PCM, mute/unmute, Test sound and unchanged paused active time), strict TypeScript/Vite, locked v0.2.2 release/NSIS build, read-only installer payload/extracted backend test, 271 artifact checks/226 local links and Git whitespace check. The same installer is 23,622,952 bytes; SHA-256 `8948ffd823d130d2380450c075a0e80ae5577facc40c964f745047d234552dff`. No backend/native behavior changed; the full backend and Rust suites were not repeated for this UI-only patch (apart from the packaged-backend payload test).

These results do not verify the user's speakers, Windows mixer, installed WebView2 decoding or the affected file. No claim that the reported silence is resolved. Native user sound-test/file outcome is required next; installation was not run over the live app. No commit/push performed.
