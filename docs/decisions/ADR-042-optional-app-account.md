# ADR-042 Optional MediaMark account on Windows

Accepted for FR-029 and B-084.

Windows uses the MediaMark Supabase project for email and password authentication. Sign-in and account creation are explicit. When Supabase requires email confirmation, the user opens the confirmation link and returns to sign in. Opening an account screen with a saved sign-in verifies the session when a connection is available. An offline verification failure keeps the saved sign-in.

Windows sends credentials through its existing authenticated loopback API with a dedicated account scope. Only the local sidecar contacts Supabase, and only the current user's Credential Manager stores the refresh token. The vault entry is scoped to the app data root and Supabase project. The desktop client uses a publishable key. Passwords, refresh tokens and provider response bodies stay out of logs and the webview response.

Signing out clears the saved session on that device. Existing local media, profiles and playback history stay available. Authentication establishes identity. Profile linking and playback synchronization still require a separate sync integration.

References [Supabase password authentication](https://supabase.com/docs/guides/auth/passwords), [Supabase publishable keys](https://supabase.com/docs/guides/getting-started/api-keys).
