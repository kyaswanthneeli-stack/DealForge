import { useEffect, useState, type FormEvent } from "react";
import { api, post, setToken } from "./api";
import { Logo, Btn, ErrorBox, err } from "./ui";
import type { User } from "./types";

type PublicConfig = {
  demo: boolean;
  registration: boolean;
  public_demo: boolean;
};
type AuthResponse = { token: string; user: User };

export function AuthPage({ onLogin }: { onLogin: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [workspace, setWorkspace] = useState("");
  const [error, setError] = useState("");
  const [config, setConfig] = useState<PublicConfig>();
  const [busy, setBusy] = useState<"login" | "register" | "demo" | null>(null);

  useEffect(() => {
    let active = true;
    api<PublicConfig>("/config")
      .then((c) => {
        if (active) setConfig(c);
      })
      .catch((e) => {
        if (active) setError(err(e));
      });
    return () => {
      active = false;
    };
  }, []);

  function changeMode(next: "login" | "register") {
    setMode(next);
    setPassword("");
    setError("");
  }

  async function authenticate(action: "login" | "register" | "demo") {
    setBusy(action);
    setError("");
    try {
      const payload =
        action === "demo"
          ? undefined
          : action === "register"
            ? { email, password, name, workspace }
            : { email, password };
      const r = await post<AuthResponse>("/auth/" + action, payload);
      setToken(r.token);
      onLogin(r.user);
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(null);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void authenticate(mode);
  }

  const registering = mode === "register";

  return (
    <div className="login-shell">
      <div className="login-left">
        <Logo />
        <div className="login-intro">
          <div className="login-line" />
          <h1>
            Better proposals.
            <br />
            Clearer decisions.
          </h1>
          <p>
            Manage the business relationship from first opportunity to client
            sign-off.
          </p>
        </div>
        <span>DealForge · Sales workspace</span>
      </div>
      <main className="login-right">
        <div className="login-form">
          <h1>{registering ? "Create account" : "Sign in"}</h1>
          <p>
            {registering
              ? "Create a private workspace for your team."
              : "Access your DealForge workspace."}
          </p>
          <form onSubmit={submit} className="form compact">
            <ErrorBox message={error} />
            {registering && (
              <>
                <label>
                  Full name
                  <input
                    autoComplete="name"
                    required
                    minLength={2}
                    maxLength={120}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Alex Morgan"
                  />
                </label>
                <label>
                  Workspace name
                  <input
                    autoComplete="organization"
                    required
                    minLength={2}
                    maxLength={120}
                    value={workspace}
                    onChange={(e) => setWorkspace(e.target.value)}
                    placeholder="Your company"
                  />
                </label>
              </>
            )}
            <label>
              Email address
              <input
                type="email"
                autoComplete="email"
                required
                maxLength={254}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                autoComplete={registering ? "new-password" : "current-password"}
                required
                minLength={registering ? 12 : 1}
                maxLength={registering ? 128 : 256}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-describedby={registering ? "password-hint" : undefined}
              />
              {registering && (
                <small id="password-hint">
                  At least 12 characters. Use a unique password.
                </small>
              )}
            </label>
            <Btn variant="primary" type="submit" disabled={busy !== null}>
              {busy === "login"
                ? "Signing in…"
                : busy === "register"
                  ? "Creating account…"
                  : registering
                    ? "Create account"
                    : "Sign in"}
            </Btn>
          </form>
          {config?.registration && (
            <div className="auth-switch">
              <span>
                {registering ? "Already have an account?" : "New to DealForge?"}
              </span>
              <button
                type="button"
                className="auth-link"
                disabled={busy !== null}
                onClick={() => changeMode(registering ? "login" : "register")}
              >
                {registering ? "Sign in" : "Create account"}
              </button>
            </div>
          )}
          {config?.public_demo && (
            <div className="demo-login">
              <strong>Explore a sample workspace</strong>
              <p>
                Try a private, temporary demo with sample deals and proposals.
                No account needed. Do not upload confidential information.
              </p>
              <Btn
                disabled={busy !== null}
                onClick={() => void authenticate("demo")}
              >
                {busy === "demo" ? "Preparing demo…" : "Demo login"}
              </Btn>
            </div>
          )}
          {config?.demo && !registering && (
            <div className="demo-login">
              <strong>Local seeded workspace</strong>
              <p>Available only when local demo seeding is enabled.</p>
              <Btn
                disabled={busy !== null}
                onClick={() => {
                  setEmail("demo@dealforge.local");
                  setPassword("DealForgeDemo!2026");
                }}
              >
                Use demo credentials
              </Btn>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
