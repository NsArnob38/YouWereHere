# ADR-043 Startup account choice and Google sign-in

Accepted for FR-029 and B-084. Supersedes the account entry points in [ADR-042](ADR-042-optional-app-account.md).

MediaMark for Windows opens at a welcome screen. The user can enter the workspace offline as a guest, continue with a saved sign-in, sign in to an existing email account, or use Google. Guest entry keeps the saved credentials and opens the existing local workspace. Connections on Windows is dedicated to playback integrations. The Windows account icon returns to the welcome screen.

Google authorization opens in the system browser using a Supabase OAuth code with PKCE (S256). Each attempt uses an unpredictable callback path and in-memory verifier, expires after three minutes, and consumes the callback at most once. Windows binds a temporary IPv4 loopback listener on port 43873 and validates the Host and callback path. The client exchanges the code only with the configured Supabase origin and saves the refresh credential using the platform storage defined in ADR-042. Cancellation discards the pending callback. The setup guide documents the allowed Windows return path and the Google OAuth client configuration.

Authentication establishes identity. Playback data and profiles stay on the device until a separate sync integration is implemented and enabled.

The Windows welcome uses the Midnight design selected by the user. Its generated artwork and the [Google sign-in logo](https://developers.google.com/identity/branding-guidelines) are bundled locally. Controls and status messages are rendered by the existing React account flow. Narrow windows stack the branding and sign-in panel.

The built-in image generator removed the mockup's interface layers and retained the midnight navy room, softly lit copper arch, media shelves and orbital lines. The asset is [midnight.webp](../../apps/desktop/public/welcome/midnight.webp).
