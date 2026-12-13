import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { apiGet, LocalApiError, type ApiConnection } from "./api";

type Account = {
  state: "signed_out" | "signed_in" | "saved" | "confirmation_required" | "google_pending" | "google_failed";
  email?: string;
};

const base = "/api/v1/account";
const errors: Record<string, string> = {
  account_invalid_login: "Check your email and password.",
  account_rate_limited: "Too many attempts. Wait a few minutes and retry.",
  account_already_signed_in: "Sign out on this device before changing accounts.",
  credential_store_unavailable: "Windows Credential Manager is unavailable.",
  account_google_disabled: "Google sign-in needs to be enabled in the MediaMark Supabase project. You can continue as a guest.",
  account_google_callback_unavailable: "MediaMark couldn't open the local sign-in callback. Wait a moment and retry.",
  account_browser_unavailable: "MediaMark couldn't open your default browser.",
};

function accountState(response: unknown): Account {
  if (!response || typeof response !== "object" || !("state" in response)) throw new Error("Invalid account response");
  const { state } = response;
  if (state === "signed_out" || state === "confirmation_required" || state === "google_pending" || state === "google_failed") return { state };
  if ((state === "saved" || state === "signed_in") && "email" in response && typeof response.email === "string") {
    return { state, email: response.email };
  }
  throw new Error("Invalid account response");
}

export function CloudAccount({ connection, service, enter, returning }: {
  connection: ApiConnection | null;
  service: ReactNode;
  enter: () => void;
  returning: boolean;
}) {
  const [account, setAccount] = useState<Account | null>(null);
  const [busy, setBusy] = useState(false);
  const [google, setGoogle] = useState(false);
  const [message, setMessage] = useState("");
  const [showEmail, setShowEmail] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const password = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const left = useRef(false);
  const googleAttempt = useRef<Promise<Account> | null>(null);

  useEffect(() => { if (returning) heading.current?.focus(); }, [returning]);

  useEffect(() => {
    if (!connection) return;
    const controller = new AbortController();
    setAccount(null);
    setMessage("");
    apiGet(connection, base, AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]))
      .then(value => { if (!controller.signal.aborted) setAccount(accountState(value)); })
      .catch(() => { if (!controller.signal.aborted) setMessage("Account status is unavailable."); });
    return () => controller.abort();
  }, [connection, attempt]);

  useEffect(() => {
    if (!google || !connection) return;
    const controller = new AbortController();
    let timer: number;
    async function poll(activeConnection: ApiConnection) {
      try {
        const after = accountState(await apiGet(activeConnection, base + "/google-status",
          AbortSignal.any([controller.signal, AbortSignal.timeout(11000)])));
        if (controller.signal.aborted) return;
        if (after.state === "google_pending") {
          timer = window.setTimeout(() => void poll(activeConnection), 750);
          return;
        }
        setGoogle(false);
        if (after.state === "signed_in") enter();
        else setMessage("Google sign-in was canceled or expired. Try again.");
      } catch {
        if (!controller.signal.aborted) {
          setGoogle(false);
          setMessage("Could not check Google sign-in. Try again.");
        }
      }
    }
    void poll(connection);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [connection, enter, google]);

  async function change(operation: string, body?: object) {
    if (!connection || busy || google) return;
    setBusy(true);
    setMessage("");
    try {
      const request = apiGet(connection, base + "/" + operation, AbortSignal.timeout(15000), "POST", body).then(accountState);
      if (operation === "google-start") googleAttempt.current = request;
      const after = await request;
      if (left.current) return;
      if (after.state === "google_pending") setGoogle(true);
      else if (after.state === "signed_in") enter();
      else {
        setAccount(after);
        if (after.state === "confirmation_required") setMessage("Confirm your email, then sign in again.");
        if (operation === "refresh" && after.state === "signed_out") setMessage("Your saved session expired. Sign in again.");
      }
    } catch (error) {
      if (!left.current) setMessage(error instanceof LocalApiError && errors[error.code]
        ? errors[error.code] : "Could not complete the account request. Try again when online.");
    } finally {
      googleAttempt.current = null;
      if (!left.current) setBusy(false);
    }
  }

  function cancelGoogle(leave: boolean) {
    if (leave) left.current = true;
    setGoogle(false);
    if (connection && (google || googleAttempt.current)) {
      const cancel = () => apiGet(connection, base + "/google-cancel", AbortSignal.timeout(15000), "POST");
      void (googleAttempt.current ? googleAttempt.current.then(cancel, cancel) : cancel()).catch(() => {});
    }
    if (leave) enter();
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const secret = password.current;
    if (!secret || busy) return;
    const email = new FormData(event.currentTarget).get("email");
    if (typeof email !== "string") return;
    const body = { email: email.trim(), password: secret.value };
    secret.value = "";
    void change("sign-in", body);
  }

  return <main className="welcome-screen" aria-labelledby="welcome-title">
    <header className="welcome-intro">
      <div className="welcome-brand"><span className="brand-symbol" aria-hidden="true">M<span /></span>MediaMark</div>
      <h1 id="welcome-title" ref={heading} tabIndex={-1}>Make yourself<br />at home</h1>
    </header>
    <div className="welcome-card">
      <div className="welcome-actions">
        {account?.email ? <>
          <button className="primary-button" disabled={busy} onClick={() => void change("refresh")}>Continue as {account.email}</button>
          <button className="welcome-link" disabled={busy} onClick={() => void change("sign-out")}>Sign out on this device</button>
        </> : <button className="welcome-google" disabled={!account || busy || google}
          onClick={() => void change("google-start")}>
          <img src="/welcome/google-g.png" alt="" width={18} height={18} />Continue with Google
        </button>}
        <button type="button" className="welcome-guest" onClick={() => cancelGoogle(true)}>Continue as guest</button>
        {google && <>
          <p role="status">Finish signing in in your browser, then return to MediaMark.</p>
          <button className="welcome-link" onClick={() => cancelGoogle(false)}>Cancel Google sign-in</button>
        </>}
        {account && !account.email && !google && <>
          <button className="welcome-link" aria-expanded={showEmail} disabled={busy}
            onClick={() => setShowEmail(value => !value)}>Sign in with email</button>
          {showEmail && <form onSubmit={submit} className="connector-form">
            <label>Account email<input name="email" type="email" autoComplete="username" required maxLength={254} disabled={busy} /></label>
            <label>Account password<input ref={password} type="password" autoComplete="current-password" required maxLength={256} disabled={busy} /></label>
            <button disabled={busy}>Sign in</button>
          </form>}
        </>}
        {busy && <p role="status">Working on your sign-in…</p>}
        {message && <p role="alert">{message}</p>}
        {connection && !account && message && <button className="welcome-link" onClick={() => setAttempt(n => n + 1)}>Retry account status</button>}
      </div>
      {service}
    </div>
  </main>;
}
