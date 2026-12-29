import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowUpRight,
  Plus,
  Search,
  FileText,
  CalendarDays,
  ChevronRight,
  Upload,
  ExternalLink,
  MessageSquare,
  Activity as ActivityIcon,
  CheckCircle2,
  AlertCircle,
  RotateCcw,
  ChevronDown,
} from "lucide-react";
import { api, post, put, download } from "./api";
import {
  Btn,
  PageHeader,
  Panel,
  LinkButton,
  ProposalTable,
  Pipeline,
  Status,
  Empty,
  ErrorBox,
  Dialog,
  CopyButton,
  roomLink,
  money,
  dateLabel,
  err,
} from "./ui";
import {
  stages,
  type Deal,
  type Overview,
  type Proposal,
  type Room,
  type Run,
  type Doc,
  type Message,
  type User,
} from "./types";

export type Navigate = (page: string, id?: number) => void;
export type Refresh = () => Promise<void>;

export function Dashboard({
  overview,
  deals,
  proposals,
  go,
}: {
  overview: Overview;
  deals: Deal[];
  proposals: Proposal[];
  go: Navigate;
}) {
  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Track your deals, proposals and client decisions."
        actions={
          <Btn variant="primary" onClick={() => go("deals", 0)}>
            <Plus size={17} /> Create deal
          </Btn>
        }
      />
      <div className="dashboard-meta">
        <span>Commercial snapshot</span>
        <span>
          <CalendarDays size={14} /> As of {dateLabel(overview.as_of)}
        </span>
      </div>
      <div className="metrics commercial-metrics">
        {[
          [
            "Open pipeline",
            money(overview.open_value_cents),
            overview.open_count + " active deals",
          ],
          [
            "Closed won",
            money(overview.won_value_cents),
            "Total won deal value",
          ],
          [
            "Win rate",
            overview.win_rate === null ? "—" : overview.win_rate + "%",
            "Of closed deals",
          ],
          [
            "Proposals in draft",
            String(overview.awaiting_approval),
            overview.proposal_count + " total proposals",
          ],
        ].map(([label, value, meta]) => (
          <div
            className={
              "metric " + (label === "Open pipeline" ? "metric-lead" : "")
            }
            key={label}
          >
            <span>{label}</span>
            <strong>{value}</strong>
            <small>{meta}</small>
          </div>
        ))}
      </div>
      <div className="dashboard-columns pipeline-section">
        <Panel
          title="Sales pipeline"
          action={<LinkButton label="View deals" onClick={() => go("deals")} />}
        >
          <div className="panel-sub">Open opportunity value by stage</div>
          <Pipeline overview={overview} />
          <div className="panel-foot">
            <span>Open pipeline total</span>
            <strong>{money(overview.open_value_cents)}</strong>
          </div>
        </Panel>
        <Panel
          title="Upcoming actions"
          action={
            <span className="muted small">
              {overview.upcoming.length} scheduled
            </span>
          }
        >
          <div className="action-list">
            {overview.upcoming.length ? (
              overview.upcoming.map((d) => (
                <button
                  className="action-item"
                  key={d.id}
                  onClick={() => go("deals", d.id)}
                >
                  <span className="date-tile">
                    <strong>{new Date(d.due + "T12:00").getDate()}</strong>
                    <small>
                      {new Date(d.due + "T12:00").toLocaleDateString("en-US", {
                        month: "short",
                      })}
                    </small>
                  </span>
                  <span className="action-content">
                    <strong>{d.title}</strong>
                    <small>
                      {d.client} · {d.stage}
                    </small>
                  </span>
                  <ChevronRight size={16} />
                </button>
              ))
            ) : (
              <Empty
                title="No scheduled actions"
                description="Set a follow-up date on a deal."
              />
            )}
          </div>
        </Panel>
      </div>
      <Panel
        title="Recent proposals"
        action={
          <LinkButton label="All proposals" onClick={() => go("proposals")} />
        }
      >
        <ProposalTable
          items={proposals.slice(0, 5)}
          deals={deals}
          open={(id) => go("proposals", id)}
        />
      </Panel>
      <div className="dashboard-columns lower">
        <Panel title="Recent activity">
          <div className="activity-list">
            {overview.activity.length ? (
              overview.activity.slice(0, 5).map((a) => (
                <div className="activity-row" key={a.id}>
                  <span className="activity-icon">
                    <ActivityIcon size={15} />
                  </span>
                  <div>
                    <strong>{a.detail}</strong>
                    <small>
                      {deals.find((d) => d.id === a.deal_id)?.client || "Deal"}
                    </small>
                  </div>
                  <small>{dateLabel(a.created_at)}</small>
                </div>
              ))
            ) : (
              <Empty
                title="No activity yet"
                description="New events will appear as you work."
              />
            )}
          </div>
        </Panel>
        <Panel
          title="Agent execution"
          action={<LinkButton label="View runs" onClick={() => go("agents")} />}
        >
          <div className="run-summary">
            {Object.entries(overview.runs).map(([s, n]) => (
              <div key={s}>
                <Status value={s} />
                <strong>{n}</strong>
              </div>
            ))}
          </div>
          <div className="panel-foot">
            Counts from recorded workflow executions.
          </div>
        </Panel>
      </div>
    </>
  );
}

const blankDeal: Omit<Deal, "id" | "updated_at"> = {
  title: "",
  client: "",
  contact: "",
  requirements: "",
  stage: "Discovery",
  value_cents: 0,
  due: "",
};
export function Deals({
  deals,
  selected,
  refresh,
  go,
}: {
  deals: Deal[];
  selected: number | undefined;
  refresh: Refresh;
  go: Navigate;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All stages");
  const [form, setForm] = useState<Omit<Deal, "id" | "updated_at">>(blankDeal);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const deal = deals.find((d) => d.id === selected);
  useEffect(() => {
    setForm(deal ?? blankDeal);
    setError("");
    setDocs([]);
    if (deal)
      api<Doc[]>("/deals/" + deal.id + "/documents")
        .then(setDocs)
        .catch((e) => setError(err(e)));
  }, [selected, deal]);
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = deal
        ? await put<Deal>("/deals/" + deal.id, form)
        : await post<Deal>("/deals", form);
      await refresh();
      go("deals", result.id);
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function uploadFile(file: File) {
    if (!deal) return;
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      body.append("file", file);
      const d = await api<Doc>("/deals/" + deal.id + "/documents", {
        method: "POST",
        body,
      });
      setDocs((old) => [...old, d]);
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function start(generate: boolean) {
    if (!deal) return;
    if (generate && deal.value_cents <= 0) {
      setError("Enter and save a positive deal value before generating.");
      return;
    }
    if (
      generate &&
      (form.value_cents !== deal.value_cents ||
        form.requirements !== deal.requirements ||
        form.title !== deal.title ||
        form.client !== deal.client)
    ) {
      setError("Save your deal changes before generating a proposal.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (generate) {
        await post("/deals/" + deal.id + "/generate", {});
        await refresh();
        go("agents");
      } else {
        const p = await post<Proposal>("/proposals", { deal_id: deal.id });
        await refresh();
        go("proposals", p.id);
      }
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  const filtered = deals.filter(
    (d) =>
      (filter === "All stages" || d.stage === filter) &&
      [d.title, d.client, d.contact]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  if (selected !== undefined)
    return (
      <>
        <PageHeader
          title={deal ? deal.title : "Create deal"}
          subtitle={
            deal ? deal.client : "Capture opportunity details and requirements."
          }
          actions={<Btn onClick={() => go("deals")}>Back to deals</Btn>}
        />
        <ErrorBox message={error} />
        <div className="detail-grid">
          <Panel title="Deal details">
            <form className="form" onSubmit={save}>
              <div className="form-row">
                <label>
                  Deal name
                  <input
                    required
                    minLength={2}
                    value={form.title}
                    onChange={(e) =>
                      setForm({ ...form, title: e.target.value })
                    }
                  />
                </label>
                <label>
                  Client company
                  <input
                    required
                    minLength={2}
                    value={form.client}
                    onChange={(e) =>
                      setForm({ ...form, client: e.target.value })
                    }
                  />
                </label>
              </div>
              <div className="form-row">
                <label>
                  Primary contact
                  <input
                    value={form.contact}
                    onChange={(e) =>
                      setForm({ ...form, contact: e.target.value })
                    }
                  />
                </label>
                <label>
                  Pipeline stage
                  <select
                    value={form.stage}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        stage: e.target.value as Deal["stage"],
                      })
                    }
                  >
                    {stages.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
              </div>
              <div className="form-row">
                <label>
                  Estimated value (USD)
                  <input
                    type="number"
                    min="0"
                    step=".01"
                    value={form.value_cents / 100}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        value_cents: Math.round(Number(e.target.value) * 100),
                      })
                    }
                  />
                </label>
                <label>
                  Follow-up date
                  <input
                    type="date"
                    value={form.due}
                    onChange={(e) => setForm({ ...form, due: e.target.value })}
                  />
                </label>
              </div>
              <label>
                Requirements and context
                <textarea
                  rows={9}
                  value={form.requirements}
                  onChange={(e) =>
                    setForm({ ...form, requirements: e.target.value })
                  }
                  placeholder="Business objectives, scope, constraints and acceptance criteria"
                />
              </label>
              <div className="actions">
                <Btn type="submit" variant="primary" disabled={busy}>
                  {busy ? "Working…" : deal ? "Save changes" : "Create deal"}
                </Btn>
              </div>
            </form>
          </Panel>
          <div className="detail-side">
            <Panel title="Source documents">
              <div className="section-body">
                {deal ? (
                  <>
                    <label className="upload-box">
                      <Upload size={20} />
                      <strong>Upload requirements</strong>
                      <small>PDF, DOCX or TXT · up to 10 MB</small>
                      <input
                        type="file"
                        accept=".pdf,.docx,.txt"
                        disabled={busy}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) void uploadFile(file);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    {docs.map((d) => (
                      <div className="doc-share" key={d.id}>
                        <button
                          className="document-row"
                          onClick={() =>
                            download(d.id, d.name).catch((e) =>
                              setError(err(e)),
                            )
                          }
                        >
                          <FileText size={16} />
                          <span>
                            {d.name}
                            <small>
                              {d.characters.toLocaleString()} characters
                              extracted
                            </small>
                          </span>
                          <ExternalLink size={14} />
                        </button>
                        <label className="inline-check">
                          <input
                            type="checkbox"
                            checked={d.share_with_client}
                            onChange={async (e) => {
                              try {
                                const updated = await api<Doc>(
                                  "/documents/" +
                                    d.id +
                                    "/share?shared=" +
                                    e.target.checked,
                                  { method: "PATCH" },
                                );
                                setDocs((old) =>
                                  old.map((doc) =>
                                    doc.id === d.id ? updated : doc,
                                  ),
                                );
                              } catch (e) {
                                setError(err(e));
                              }
                            }}
                          />{" "}
                          Share with client on publish
                        </label>
                      </div>
                    ))}
                  </>
                ) : (
                  <p className="muted">Save the deal to attach documents.</p>
                )}
              </div>
            </Panel>
            {deal && (
              <Panel title="Next step">
                <div className="section-body stacked">
                  <div className="investment-preview">
                    <span>Proposed investment</span>
                    <strong>
                      {deal.value_cents > 0
                        ? money(deal.value_cents)
                        : "Not set"}
                    </strong>
                    <small>Based on the saved deal value</small>
                  </div>
                  <Btn
                    variant="primary"
                    disabled={busy || deal.value_cents <= 0}
                    onClick={() => void start(true)}
                  >
                    Generate proposal <ArrowUpRight size={15} />
                  </Btn>
                  <Btn disabled={busy} onClick={() => void start(false)}>
                    Create blank proposal
                  </Btn>
                  <p className="small muted">
                    {deal.value_cents <= 0
                      ? "Enter a positive estimated value and save the deal to generate a proposal."
                      : "Pricing is allocated across the scope and reconciled to the saved deal value. Review the draft before publishing."}
                  </p>
                </div>
              </Panel>
            )}
          </div>
        </div>
      </>
    );
  return (
    <>
      <PageHeader
        title="Deals"
        subtitle="Manage opportunities from discovery to close."
        actions={
          <Btn variant="primary" onClick={() => go("deals", 0)}>
            <Plus size={17} /> Create deal
          </Btn>
        }
      />
      <div className="toolbar">
        <div className="search">
          <Search size={17} />
          <input
            aria-label="Search deals"
            placeholder="Search deals or clients"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          aria-label="Filter by stage"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option>All stages</option>
          {stages.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <span className="muted small">{filtered.length} deals</span>
      </div>
      <section className="panel">
        {filtered.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Deal</th>
                  <th>Client / contact</th>
                  <th>Stage</th>
                  <th className="right">Estimated value</th>
                  <th>Follow-up</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <button
                        className="table-name"
                        onClick={() => go("deals", d.id)}
                      >
                        <span className="company-icon">
                          {d.client.slice(0, 2).toUpperCase()}
                        </span>
                        <span>
                          {d.title}
                          <small>DL-{String(d.id).padStart(4, "0")}</small>
                        </span>
                      </button>
                    </td>
                    <td>
                      {d.client}
                      <small className="block muted">
                        {d.contact || "No contact"}
                      </small>
                    </td>
                    <td>
                      <Status value={d.stage} />
                    </td>
                    <td className="right number">{money(d.value_cents)}</td>
                    <td>{dateLabel(d.due)}</td>
                    <td>
                      <button
                        className="icon-btn"
                        aria-label={"Open " + d.title}
                        onClick={() => go("deals", d.id)}
                      >
                        <ChevronRight size={17} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty
            title="No matching deals"
            description="Change the filters or create a new opportunity."
          />
        )}
      </section>
    </>
  );
}

export function Proposals({
  items,
  deals,
  go,
}: {
  items: Proposal[];
  deals: Deal[];
  go: Navigate;
}) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All statuses");
  const filtered = items.filter(
    (p) =>
      (status === "All statuses" || status === p.status) &&
      [p.title, deals.find((d) => d.id === p.deal_id)?.client]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return (
    <>
      <PageHeader
        title="Proposals"
        subtitle="Draft, review and approve client documents."
        actions={
          <Btn variant="primary" onClick={() => go("deals")}>
            <Plus size={17} /> New proposal
          </Btn>
        }
      />
      <div className="toolbar">
        <div className="search">
          <Search size={17} />
          <input
            aria-label="Search proposals"
            placeholder="Search proposals"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          {[
            "All statuses",
            "Draft",
            "Approved",
            "Published",
            "Changes requested",
            "Accepted",
            "Rejected",
          ].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <span className="small muted">{filtered.length} proposals</span>
      </div>
      <section className="panel">
        <ProposalTable
          items={filtered}
          deals={deals}
          open={(id) => go("proposals", id)}
        />
      </section>
    </>
  );
}

export function Rooms({ rooms, refresh }: { rooms: Room[]; refresh: Refresh }) {
  const [selected, setSelected] = useState<Room | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (selected) {
      api<Message[]>("/rooms/" + selected.id + "/messages")
        .then(setMessages)
        .catch((e) => setError(err(e)));
    }
  }, [selected]);
  async function reply(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    try {
      setMessages(
        await post<Message[]>("/rooms/" + selected.id + "/messages", { body }),
      );
      setBody("");
      await refresh();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeader
        title="DealRooms"
        subtitle="Shared proposals, client questions and decisions."
      />
      <section className="panel">
        {rooms.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Proposal / client</th>
                  <th>Status</th>
                  <th className="right">Value</th>
                  <th>Published</th>
                  <th>Client access</th>
                </tr>
              </thead>
              <tbody>
                {rooms.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <button
                        className="table-name"
                        onClick={() => {
                          setSelected(r);
                          setError("");
                        }}
                      >
                        <span className="table-icon">
                          <FileText size={16} />
                        </span>
                        <span>
                          {r.snapshot.title}
                          <small>{r.snapshot.client}</small>
                        </span>
                      </button>
                    </td>
                    <td>
                      <Status value={r.status} />
                    </td>
                    <td className="right number">
                      {money(r.snapshot.total_cents)}
                    </td>
                    <td>{dateLabel(r.created_at)}</td>
                    <td>
                      <div className="actions">
                        <CopyButton value={roomLink(r.token)} />
                        <a
                          className="icon-btn"
                          href={roomLink(r.token)}
                          target="_blank"
                          rel="noreferrer"
                          aria-label="Open client DealRoom"
                        >
                          <ExternalLink size={17} />
                        </a>
                        <button
                          className="icon-btn"
                          onClick={() => setSelected(r)}
                          aria-label="Client messages"
                        >
                          <MessageSquare size={17} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty
            title="No DealRooms published"
            description="Approve a proposal, then publish it to create a client link."
          />
        )}
      </section>
      {selected && (
        <Dialog
          title={selected.snapshot.client + " · client questions"}
          onClose={() => setSelected(null)}
        >
          <div className="section-body">
            <ErrorBox message={error} />
            <Thread messages={messages} />
            <form className="form compact" onSubmit={reply}>
              <label>
                Reply to client
                <textarea
                  required
                  rows={3}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                />
              </label>
              <Btn disabled={busy} variant="primary" type="submit">
                Send reply
              </Btn>
            </form>
          </div>
        </Dialog>
      )}
    </>
  );
}

export function Thread({ messages }: { messages: Message[] }) {
  return (
    <div className="thread">
      {messages.length ? (
        messages.map((m) => (
          <div key={m.id} className={"message " + m.side}>
            <div>
              <strong>{m.author}</strong>
              <small>{dateLabel(m.created_at)}</small>
            </div>
            <p>{m.body}</p>
          </div>
        ))
      ) : (
        <p className="muted">No questions or replies yet.</p>
      )}
    </div>
  );
}

export function Agents({
  runs,
  deals,
  refresh,
  go,
  user,
}: {
  runs: Run[];
  deals: Deal[];
  refresh: Refresh;
  go: Navigate;
  user: User;
}) {
  const [expanded, setExpanded] = useState<number | null>(runs[0]?.id ?? null);
  const [filter, setFilter] = useState("All runs");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const hasActiveRuns = runs.some(
    (run) => run.status === "Queued" || run.status === "Running",
  );
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        await refresh();
      } catch (e) {
        if (!cancelled) setError(err(e));
      } finally {
        if (!cancelled) timer = setTimeout(poll, hasActiveRuns ? 1000 : 4000);
      }
    }
    timer = setTimeout(poll, hasActiveRuns ? 1000 : 4000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [refresh, hasActiveRuns]);
  async function retry(id: number) {
    setBusy(true);
    setError("");
    try {
      const r = await post<Run>("/workflows/" + id + "/retry");
      setExpanded(r.id);
      await refresh();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  const visible = runs.filter(
    (r) => filter === "All runs" || r.status === filter,
  );
  return (
    <>
      <PageHeader
        title="Agent Operations"
        subtitle="Inspect proposal workflows, tool execution and validation."
        actions={
          <Btn onClick={() => void refresh().catch((e) => setError(err(e)))}>
            <RotateCcw size={15} /> Refresh
          </Btn>
        }
      />
      <ErrorBox message={error} />
      <div className="notice quota-notice">
        <span>
          <strong>
            {user.generation.remaining} of {user.generation.daily_limit} AI
            generations remaining today.
          </strong>{" "}
          Resets at midnight UTC. Only successfully saved generations use an
          allowance.
        </span>
      </div>
      {!user.generation_available && (
        <div className="notice">
          <AlertCircle size={18} />
          <span>
            <strong>Proposal generation is unavailable.</strong> Contact your
            workspace administrator. Manual editing and publishing remain
            available.
          </span>
        </div>
      )}
      <div className="metrics narrow">
        {["Queued", "Running", "Completed", "Failed"].map((s) => (
          <div className="metric" key={s}>
            <Status value={s} />
            <strong>{runs.filter((r) => r.status === s).length}</strong>
          </div>
        ))}
      </div>
      <div className="toolbar">
        <select
          value={filter}
          aria-label="Filter workflows"
          onChange={(e) => setFilter(e.target.value)}
        >
          {["All runs", "Queued", "Running", "Completed", "Failed"].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <span className="small muted">
          {visible.length} executions · updates automatically
        </span>
      </div>
      <Panel title="Execution history">
        {visible.length ? (
          visible.map((r) => (
            <div key={r.id} className="execution">
              <button
                className="execution-row"
                onClick={() => setExpanded(expanded === r.id ? null : r.id)}
                aria-expanded={expanded === r.id}
              >
                <ChevronDown
                  size={17}
                  className={expanded === r.id ? "" : "collapsed"}
                />
                <div>
                  <strong>
                    {deals.find((d) => d.id === r.deal_id)?.title || "Deal"}
                  </strong>
                  <small>
                    RUN-{String(r.id).padStart(4, "0")} ·{" "}
                    {r.section || "Full proposal"}
                    {r.retry_of ? " · retry #" + r.retry_of : ""}
                  </small>
                </div>
                <Status value={r.status} />
                <span className="number muted">
                  {r.duration_ms === null
                    ? "—"
                    : (r.duration_ms / 1000).toFixed(2) + "s"}
                </span>
                <span className="muted">{dateLabel(r.started_at)}</span>
              </button>
              {expanded === r.id && (
                <div className="execution-detail">
                  <ErrorBox message={r.error} />
                  <div className="timeline">
                    {r.events.length ? (
                      r.events.map((e, i) => (
                        <div className="timeline-step" key={i}>
                          <span
                            className={
                              "timeline-icon " + e.status.toLowerCase()
                            }
                          >
                            {e.status === "Completed" ? (
                              <CheckCircle2 size={18} />
                            ) : (
                              <AlertCircle size={18} />
                            )}
                          </span>
                          <div>
                            <strong>{e.name}</strong>
                            <p>{e.summary}</p>
                          </div>
                          <span className="number muted">
                            {e.duration_ms} ms
                          </span>
                        </div>
                      ))
                    ) : (
                      <p className="muted">No completed steps recorded yet.</p>
                    )}
                  </div>
                  <div className="actions">
                    {r.status === "Failed" && (
                      <Btn disabled={busy} onClick={() => void retry(r.id)}>
                        <RotateCcw size={15} /> Retry workflow
                      </Btn>
                    )}
                    {r.proposal_id && (
                      <Btn onClick={() => go("proposals", r.proposal_id!)}>
                        Open proposal
                      </Btn>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))
        ) : (
          <Empty
            title="No workflow executions"
            description="Generate a proposal from a deal to see actual execution steps and results."
            action={<Btn onClick={() => go("deals")}>Go to deals</Btn>}
          />
        )}
      </Panel>
    </>
  );
}

export function Analytics({
  overview,
  proposals,
  rooms,
}: {
  overview: Overview;
  proposals: Proposal[];
  rooms: Room[];
}) {
  const outcomes = [
    "Draft",
    "Approved",
    "Published",
    "Changes requested",
    "Accepted",
    "Rejected",
  ];
  return (
    <>
      <PageHeader
        title="Analytics"
        subtitle="Deal performance and proposal outcomes from workspace records."
      />
      <div className="metrics">
        <div className="metric">
          <span>Open pipeline</span>
          <strong>{money(overview.open_value_cents)}</strong>
        </div>
        <div className="metric">
          <span>Won value</span>
          <strong>{money(overview.won_value_cents)}</strong>
        </div>
        <div className="metric">
          <span>Closed win rate</span>
          <strong>
            {overview.win_rate === null ? "—" : overview.win_rate + "%"}
          </strong>
        </div>
        <div className="metric">
          <span>Published rooms</span>
          <strong>{rooms.length}</strong>
        </div>
      </div>
      <div className="dashboard-columns">
        <Panel title="Open opportunity value">
          <Pipeline overview={overview} />
        </Panel>
        <Panel title="Proposal outcomes">
          <div className="run-summary">
            {outcomes.map((s) => (
              <div key={s}>
                <Status value={s} />
                <strong>
                  {proposals.filter((p) => p.status === s).length}
                </strong>
              </div>
            ))}
          </div>
        </Panel>
      </div>
      <Panel title="Pipeline breakdown">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Stage</th>
                <th className="right">Deals</th>
                <th className="right">Value</th>
              </tr>
            </thead>
            <tbody>
              {overview.pipeline.map((p) => (
                <tr key={p.stage}>
                  <td>
                    <Status value={p.stage} />
                  </td>
                  <td className="right">{p.count}</td>
                  <td className="right number">{money(p.value_cents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}

export function SettingsPage({
  user,
  update,
}: {
  user: User;
  update: (u: User) => void;
}) {
  const [name, setName] = useState(user.workspace.name);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      update(
        await api<User>("/workspace", {
          method: "PATCH",
          body: JSON.stringify({ name }),
        }),
      );
      setSaved(true);
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Manage your workspace, account and generation allowance."
      />
      <div className="settings-grid">
        <Panel title="Workspace">
          <form className="form" onSubmit={save}>
            <ErrorBox message={error} />
            <label>
              Workspace name
              <input
                required
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  setSaved(false);
                }}
              />
            </label>
            <label>
              Currency
              <input readOnly value={user.workspace.currency} />
            </label>
            <div className="actions">
              <Btn disabled={busy} variant="primary" type="submit">
                Save workspace
              </Btn>
              {saved && (
                <span role="status" className="success-text">
                  Saved
                </span>
              )}
            </div>
          </form>
        </Panel>
        <Panel title="Account">
          <div className="form">
            <label>
              Name
              <input readOnly value={user.name} />
            </label>
            <label>
              Email
              <input
                readOnly
                value={
                  user.demo_expires_at ? "Temporary demo session" : user.email
                }
              />
            </label>
          </div>
        </Panel>
        <Panel title="Generation allowance">
          <div className="section-body allowance-body">
            <span className="muted small">Available today</span>
            <div className="allowance-count">
              <strong>{user.generation.remaining}</strong>
              <span>of {user.generation.daily_limit} generations</span>
            </div>
            <progress
              aria-label="Daily generation allowance remaining"
              max={Math.max(1, user.generation.daily_limit)}
              value={user.generation.remaining}
            />
            <p className="muted small">
              Resets at midnight UTC. Unsuccessful attempts restore reserved
              allowance. Shared application limits also apply.
            </p>
          </div>
        </Panel>
      </div>
    </>
  );
}
