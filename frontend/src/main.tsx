import React, {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  BriefcaseBusiness,
  FileText,
  PanelsTopLeft,
  Workflow,
  ChartNoAxesCombined,
  Settings,
  ChevronDown,
  LogOut,
  Menu,
  ChevronRight,
  X,
  Building2,
} from "lucide-react";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "./styles.css";
import { api, hasToken, post, setToken } from "./api";
import { Logo, Btn, ErrorBox, Loading, err, Empty } from "./ui";
import {
  Dashboard,
  Deals,
  Proposals,
  Rooms,
  Agents,
  Analytics,
  SettingsPage,
} from "./pages";
import { Editor } from "./editor";
import { ClientRoom } from "./client";
import type { User, Deal, Proposal, Overview, Room, Run } from "./types";

const navigation = [
  ["overview", "Overview", LayoutDashboard],
  ["deals", "Deals", BriefcaseBusiness],
  ["proposals", "Proposals", FileText],
  ["rooms", "DealRooms", PanelsTopLeft],
  ["agents", "Agent Operations", Workflow],
  ["analytics", "Analytics", ChartNoAxesCombined],
  ["settings", "Settings", Settings],
] as const;
function route() {
  const [page, id] = location.hash.slice(1).split("/");
  return {
    page: navigation.some((n) => n[0] === page) ? page : "overview",
    id: id !== undefined ? Number(id) : undefined,
  };
}
function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    api<{ demo: boolean }>("/config")
      .then((c) => setDemo(c.demo))
      .catch(() => null);
  }, []);
  async function signIn(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await post<{ token: string; user: User }>("/auth/login", {
        email,
        password,
      });
      setToken(r.token);
      onLogin(r.user);
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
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
          <h1>Sign in</h1>
          <p>Access your DealForge workspace.</p>
          <form onSubmit={signIn} className="form compact">
            <ErrorBox message={error} />
            <label>
              Email address
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <Btn variant="primary" type="submit" disabled={busy}>
              {busy ? "Signing in…" : "Sign in"}
            </Btn>
          </form>
          {demo && (
            <div className="demo-login">
              <strong>Demonstration workspace</strong>
              <p>Use the seeded sample records to explore DealForge.</p>
              <Btn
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
function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(hasToken());
  const [locationState, setLocationState] = useState(route);
  const [mobile, setMobile] = useState(false);
  const [account, setAccount] = useState(false);
  const [deals, setDeals] = useState<Deal[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [overview, setOverview] = useState<Overview>();
  const [error, setError] = useState("");
  const dirtyRef = useRef(false);
  useEffect(() => {
    if (hasToken())
      api<User>("/me")
        .then(setUser)
        .catch(() => setToken(""))
        .finally(() => setChecking(false));
    const expire = () => {
      setUser(null);
      setOverview(undefined);
    };
    window.addEventListener("session-expired", expire);
    return () => window.removeEventListener("session-expired", expire);
  }, []);
  const refresh = useCallback(async () => {
    const [d, p, r, w, o] = await Promise.all([
      api<Deal[]>("/deals"),
      api<Proposal[]>("/proposals"),
      api<Room[]>("/rooms"),
      api<Run[]>("/workflows"),
      api<Overview>("/overview"),
    ]);
    setDeals(d);
    setProposals(p);
    setRooms(r);
    setRuns(w);
    setOverview(o);
    setError("");
  }, []);
  useEffect(() => {
    if (user) void refresh().catch((e) => setError(err(e)));
  }, [user, refresh]);
  useEffect(() => {
    const listener = () => {
      setLocationState(route());
      setMobile(false);
    };
    const before = (e: BeforeUnloadEvent) => {
      if (dirtyRef.current) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("hashchange", listener);
    window.addEventListener("beforeunload", before);
    return () => {
      window.removeEventListener("hashchange", listener);
      window.removeEventListener("beforeunload", before);
    };
  }, []);
  function go(page: string, id?: number) {
    if (
      dirtyRef.current &&
      !confirm("Leave this proposal with unsaved changes?")
    )
      return;
    dirtyRef.current = false;
    location.hash = page + (id !== undefined ? "/" + id : "");
    setLocationState({ page, id });
    setMobile(false);
    window.scrollTo(0, 0);
  }
  function signOut() {
    if (dirtyRef.current && !confirm("Sign out with unsaved changes?")) return;
    setToken("");
    setUser(null);
    setOverview(undefined);
    setAccount(false);
  }
  if (checking) return <Loading />;
  if (!user) return <Login onLogin={setUser} />;
  const { page, id } = locationState;
  const title = navigation.find((n) => n[0] === page)?.[1] || "Overview";
  const selected = proposals.find((p) => p.id === id);
  const selectedDeal = deals.find((d) => d.id === selected?.deal_id);
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (mobile ? "mobile-open" : "")}>
        <div className="sidebar-brand">
          <Logo />
          <button
            className="mobile-close icon-btn"
            onClick={() => setMobile(false)}
            aria-label="Close menu"
          >
            <X size={20} />
          </button>
        </div>
        <button className="workspace-selector" onClick={() => go("settings")}>
          <span className="workspace-icon">
            <Building2 size={18} />
          </span>
          <span>
            <strong>{user.workspace.name}</strong>
            <small>{user.demo ? "Demo workspace" : "Workspace"}</small>
          </span>
          <ChevronDown size={15} />
        </button>
        <div className="nav-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {navigation.map(([key, label, Icon]) => (
            <button
              key={key}
              className={"nav-item " + (page === key ? "active" : "")}
              aria-current={page === key ? "page" : undefined}
              onClick={() => go(key)}
            >
              <Icon size={20} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-divider" />
          <div className="account-panel">
            <button
              className="account-button"
              onClick={() => setAccount(!account)}
              aria-expanded={account}
            >
              <span className="avatar">
                {user.name
                  .split(" ")
                  .map((n) => n[0])
                  .slice(0, 2)
                  .join("")}
              </span>
              <span>
                <strong>{user.name}</strong>
                <small>{user.email}</small>
              </span>
              <ChevronDown size={15} />
            </button>
            {account && (
              <div className="account-menu">
                <button
                  onClick={() => {
                    go("settings");
                    setAccount(false);
                  }}
                >
                  <Settings size={16} /> Account settings
                </button>
                <button onClick={signOut}>
                  <LogOut size={16} /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </aside>
      {mobile && (
        <div className="mobile-overlay" onClick={() => setMobile(false)} />
      )}
      <div className="app-main">
        <header className="topbar">
          <div className="breadcrumbs">
            <button
              className="icon-btn mobile-menu"
              onClick={() => setMobile(true)}
              aria-label="Open navigation"
            >
              <Menu size={22} />
            </button>
            <span>{user.workspace.name}</span>
            <ChevronRight size={15} />
            <strong>{title}</strong>
            {id !== undefined && (
              <>
                <ChevronRight size={15} />
                <span>
                  {page === "proposals"
                    ? "Studio"
                    : id === 0
                      ? "New"
                      : "Details"}
                </span>
              </>
            )}
          </div>
          <div className="topbar-right">
            {user.demo && <span className="demo-tag">Demo data</span>}
            <button
              className="icon-btn"
              aria-label="Sign out"
              title="Sign out"
              onClick={signOut}
            >
              <LogOut size={18} />
            </button>
          </div>
        </header>
        <main
          className={
            "main-content " +
            (page === "proposals" && id !== undefined ? "editor-content" : "")
          }
        >
          <ErrorBox message={error} />
          {!overview ? (
            error ? (
              <Btn
                onClick={() => void refresh().catch((e) => setError(err(e)))}
              >
                Retry
              </Btn>
            ) : (
              <Loading />
            )
          ) : (
            <>
              {page === "overview" && (
                <Dashboard
                  overview={overview}
                  deals={deals}
                  proposals={proposals}
                  go={go}
                />
              )}
              {page === "deals" && (
                <Deals deals={deals} selected={id} refresh={refresh} go={go} />
              )}
              {page === "proposals" &&
                (id !== undefined ? (
                  selected && selectedDeal ? (
                    <Editor
                      key={selected.id}
                      proposal={selected}
                      deal={selectedDeal}
                      refresh={refresh}
                      go={go}
                      dirtyRef={dirtyRef}
                    />
                  ) : (
                    <Empty
                      title="Proposal not found"
                      description="Select a proposal from your workspace."
                      action={
                        <Btn onClick={() => go("proposals")}>All proposals</Btn>
                      }
                    />
                  )
                ) : (
                  <Proposals items={proposals} deals={deals} go={go} />
                ))}
              {page === "rooms" && <Rooms rooms={rooms} refresh={refresh} />}
              {page === "agents" && (
                <Agents
                  runs={runs}
                  deals={deals}
                  refresh={refresh}
                  go={go}
                  user={user}
                />
              )}
              {page === "analytics" && (
                <Analytics
                  overview={overview}
                  proposals={proposals}
                  rooms={rooms}
                />
              )}
              {page === "settings" && (
                <SettingsPage user={user} update={setUser} />
              )}
            </>
          )}
        </main>
        <footer className="app-footer">
          <span>DealForge</span>
          <span>Workspace · {user.workspace.name}</span>
        </footer>
      </div>
    </div>
  );
}
const publicToken = location.pathname.startsWith("/room/")
  ? location.pathname.split("/")[2]
  : null;
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {publicToken ? <ClientRoom token={publicToken} /> : <App />}
  </React.StrictMode>,
);
