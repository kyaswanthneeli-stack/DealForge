import { useEffect, useRef, useState } from "react";
import {
  FileText,
  Plus,
  Trash2,
  CheckCircle2,
  Clock3,
  ArrowUpRight,
  History,
  Upload,
  ExternalLink,
} from "lucide-react";
import { api, post, put } from "./api";
import {
  Btn,
  Status,
  ErrorBox,
  Panel,
  Dialog,
  CopyButton,
  roomLink,
  money,
  dateLabel,
  err,
} from "./ui";
import {
  sections,
  type Section,
  type Proposal,
  type Deal,
  type Doc,
  type Room,
  type Price,
  type Milestone,
} from "./types";
import type { Refresh, Navigate } from "./pages";

const tabs = [...sections, "Pricing", "Timeline"] as const;
type Tab = (typeof tabs)[number];
export function Editor({
  proposal,
  deal,
  refresh,
  go,
  dirtyRef,
}: {
  proposal: Proposal;
  deal: Deal;
  refresh: Refresh;
  go: Navigate;
  dirtyRef: React.MutableRefObject<boolean>;
}) {
  const [draft, setDraft] = useState(proposal);
  const [tab, setTab] = useState<Tab>("Executive summary");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [room, setRoom] = useState<Room | null>(null);
  const [versions, setVersions] = useState<
    { version: number; created_at: string; snapshot: Proposal }[] | null
  >(null);
  const [historyVersion, setHistoryVersion] = useState<number | null>(null);
  const editRef = useRef(0);
  const inFlight = useRef(false);
  const editable = ["Draft", "Changes requested"].includes(draft.status);
  useEffect(() => {
    api<Doc[]>("/deals/" + deal.id + "/documents")
      .then(setDocs)
      .catch((e) => setError(err(e)));
  }, [deal.id]);
  useEffect(() => {
    dirtyRef.current = dirty;
    return () => {
      dirtyRef.current = false;
    };
  }, [dirty, dirtyRef]);
  function change(p: Partial<Proposal>) {
    editRef.current++;
    setDraft((old) => ({ ...old, ...p }));
    setDirty(true);
    setError("");
  }
  async function save() {
    if (!dirty || inFlight.current) return !dirty;
    const revision = editRef.current;
    inFlight.current = true;
    setBusy(true);
    setError("");
    try {
      const updated = await put<Proposal>("/proposals/" + draft.id, {
        title: draft.title,
        sections: draft.sections,
        pricing: draft.pricing,
        milestones: draft.milestones,
        version: draft.version,
      });
      setDraft((old) =>
        editRef.current === revision
          ? updated
          : {
              ...old,
              version: updated.version,
              updated_at: updated.updated_at,
            },
      );
      if (editRef.current === revision) {
        setDirty(false);
        dirtyRef.current = false;
      }
      return editRef.current === revision;
    } catch (e) {
      setError(err(e));
      return false;
    } finally {
      setBusy(false);
      inFlight.current = false;
    }
  }
  useEffect(() => {
    if (!dirty || !editable || error || busy) return;
    const timer = setTimeout(() => void save(), 1500);
    return () => clearTimeout(timer);
  }, [draft, dirty, editable, error, busy]);
  async function action(kind: string) {
    if (dirty && !(await save())) return;
    setBusy(true);
    setError("");
    try {
      if (kind === "publish") {
        setRoom(await post<Room>("/proposals/" + draft.id + "/publish"));
        setDraft((old) => ({ ...old, status: "Published" }));
      } else {
        setDraft(await post<Proposal>("/proposals/" + draft.id + "/" + kind));
      }
      await refresh();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function regenerate() {
    if (
      !confirm(
        "Generate this section again? Its saved text will be replaced if the workflow succeeds.",
      )
    )
      return;
    if (dirty && !(await save())) return;
    setBusy(true);
    setError("");
    try {
      await post("/deals/" + deal.id + "/generate", {
        proposal_id: draft.id,
        section: tab,
      });
      await refresh();
      go("agents");
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function history() {
    try {
      setVersions(await api("/proposals/" + draft.id + "/versions"));
      setHistoryVersion(null);
    } catch (e) {
      setError(err(e));
    }
  }
  function price(index: number, patch: Partial<Price>) {
    change({
      pricing: draft.pricing.map((p, i) =>
        i === index ? { ...p, ...patch } : p,
      ),
    });
  }
  function milestone(index: number, patch: Partial<Milestone>) {
    change({
      milestones: draft.milestones.map((m, i) =>
        i === index ? { ...m, ...patch } : m,
      ),
    });
  }
  return (
    <>
      <div className="editor-header">
        <div>
          <button
            className="textbutton back-link"
            onClick={() => go("proposals")}
          >
            ← All proposals
          </button>
          <h1>{draft.title}</h1>
          <div className="editor-meta">
            <Status value={draft.status} />
            <span>{deal.client}</span>
            <span>Version {draft.version}</span>
            <span className={dirty ? "warning-text" : "muted"}>
              {busy ? (
                "Saving / processing…"
              ) : dirty ? (
                "Unsaved changes"
              ) : (
                <>
                  <CheckCircle2 size={13} /> Saved
                </>
              )}
            </span>
          </div>
        </div>
        <div className="actions wrap">
          <Btn onClick={() => void history()}>
            <History size={16} /> Versions
          </Btn>
          {editable && (
            <>
              <Btn disabled={!dirty || busy} onClick={() => void save()}>
                Save now
              </Btn>
              <Btn
                variant="primary"
                disabled={busy}
                onClick={() => void action("approve")}
              >
                Approve proposal
              </Btn>
            </>
          )}
          {draft.status === "Approved" && (
            <>
              <Btn disabled={busy} onClick={() => void action("draft")}>
                Return to draft
              </Btn>
              <Btn
                variant="primary"
                disabled={busy}
                onClick={() => void action("publish")}
              >
                Publish proposal
              </Btn>
            </>
          )}
          {draft.status === "Published" && (
            <Btn variant="primary" onClick={() => go("rooms")}>
              View DealRoom <ArrowUpRight size={15} />
            </Btn>
          )}
        </div>
      </div>
      <ErrorBox message={error} />
      <div className="studio">
        <aside className="studio-nav">
          <h3>Document outline</h3>
          {tabs.map((t) => (
            <button
              key={t}
              className={t === tab ? "selected" : ""}
              onClick={() => setTab(t)}
            >
              <span>
                {t === "Pricing" ? (
                  "$"
                ) : t === "Timeline" ? (
                  <Clock3 size={16} />
                ) : (
                  <FileText size={16} />
                )}
              </span>
              {t}
              {sections.includes(t as Section) &&
                !!draft.sections[t as Section] && (
                  <CheckCircle2 size={13} className="complete" />
                )}
            </button>
          ))}
          <div className="studio-nav-footer">
            <FileText size={16} /> PR-{String(draft.id).padStart(4, "0")}
          </div>
        </aside>
        <div className="document-area">
          <article className="document-paper">
            <div className="doc-top">
              <span>PROPOSAL · {deal.client.toUpperCase()}</span>
              <span>v{draft.version}</span>
            </div>
            <label className="document-title-label">
              Proposal title
              <input
                className="document-title"
                value={draft.title}
                disabled={!editable}
                onChange={(e) => change({ title: e.target.value })}
              />
            </label>
            <div className="document-rule" />
            <h2>{tab}</h2>
            {tab === "Pricing" ? (
              <>
                <div className="investment-preview studio-investment">
                  <span>Deal value</span>
                  <strong>{money(deal.value_cents)}</strong>
                  <small>
                    Review line items against the agreed commercial scope.
                  </small>
                </div>
                <div className="pricing-editor">
                  {draft.pricing.map((p, i) => (
                    <div className="price-edit" key={i}>
                      <label>
                        Line item
                        <input
                          aria-label={"Line item " + (i + 1)}
                          value={p.name}
                          disabled={!editable}
                          onChange={(e) => price(i, { name: e.target.value })}
                        />
                      </label>
                      <label>
                        Qty
                        <input
                          aria-label={"Quantity " + (i + 1)}
                          type="number"
                          min="1"
                          value={p.quantity}
                          disabled={!editable}
                          onChange={(e) =>
                            price(i, { quantity: Number(e.target.value) })
                          }
                        />
                      </label>
                      <label>
                        Unit price ($)
                        <input
                          aria-label={"Unit price " + (i + 1)}
                          type="number"
                          min="0"
                          step=".01"
                          value={p.unit_cents / 100}
                          disabled={!editable}
                          onChange={(e) =>
                            price(i, {
                              unit_cents: Math.round(
                                Number(e.target.value) * 100,
                              ),
                            })
                          }
                        />
                      </label>
                      <strong>{money(p.quantity * p.unit_cents)}</strong>
                      {editable && (
                        <button
                          className="icon-btn"
                          aria-label={"Remove line " + (i + 1)}
                          onClick={() =>
                            change({
                              pricing: draft.pricing.filter((_, j) => j !== i),
                            })
                          }
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
                {editable && (
                  <Btn
                    onClick={() =>
                      change({
                        pricing: [
                          ...draft.pricing,
                          { name: "New line item", quantity: 1, unit_cents: 0 },
                        ],
                      })
                    }
                  >
                    <Plus size={16} /> Add line item
                  </Btn>
                )}
                <div className="doc-total">
                  <span>Total investment</span>
                  <strong>
                    {money(
                      draft.pricing.reduce(
                        (n, p) => n + p.quantity * p.unit_cents,
                        0,
                      ),
                    )}
                  </strong>
                </div>
              </>
            ) : tab === "Timeline" ? (
              <>
                <div className="milestone-editor">
                  {draft.milestones.map((m, i) => (
                    <div key={i} className="milestone-edit">
                      <div className="form-row">
                        <label>
                          Milestone
                          <input
                            disabled={!editable}
                            value={m.name}
                            onChange={(e) =>
                              milestone(i, { name: e.target.value })
                            }
                          />
                        </label>
                        <label>
                          Duration
                          <input
                            disabled={!editable}
                            value={m.duration}
                            onChange={(e) =>
                              milestone(i, { duration: e.target.value })
                            }
                          />
                        </label>
                      </div>
                      <label>
                        Description
                        <textarea
                          disabled={!editable}
                          rows={2}
                          value={m.description}
                          onChange={(e) =>
                            milestone(i, { description: e.target.value })
                          }
                        />
                      </label>
                      {editable && (
                        <Btn
                          variant="ghost"
                          onClick={() =>
                            change({
                              milestones: draft.milestones.filter(
                                (_, j) => j !== i,
                              ),
                            })
                          }
                        >
                          <Trash2 size={15} /> Remove milestone
                        </Btn>
                      )}
                    </div>
                  ))}
                </div>
                {editable && (
                  <Btn
                    onClick={() =>
                      change({
                        milestones: [
                          ...draft.milestones,
                          {
                            name: "New milestone",
                            duration: "To be confirmed",
                            description: "",
                          },
                        ],
                      })
                    }
                  >
                    <Plus size={16} /> Add milestone
                  </Btn>
                )}
              </>
            ) : (
              <>
                <textarea
                  aria-label={tab}
                  className="document-text"
                  disabled={!editable}
                  value={draft.sections[tab]}
                  placeholder={"Write the " + tab.toLowerCase() + "…"}
                  onChange={(e) =>
                    change({
                      sections: { ...draft.sections, [tab]: e.target.value },
                    })
                  }
                />
                <div className="doc-footer">
                  <span>
                    {draft.sections[tab].trim()
                      ? draft.sections[tab].trim().split(/\s+/).length
                      : 0}{" "}
                    words
                  </span>
                  {editable && (
                    <Btn disabled={busy} onClick={() => void regenerate()}>
                      Regenerate section
                    </Btn>
                  )}
                </div>
              </>
            )}
          </article>
        </div>
        <aside className="studio-context">
          <h3>Review context</h3>
          <div className="context-block">
            <h4>Client requirements</h4>
            <p>{deal.requirements || "No requirements recorded."}</p>
            <button className="textbutton" onClick={() => go("deals", deal.id)}>
              Edit requirements <ArrowUpRight size={13} />
            </button>
          </div>
          <div className="context-block">
            <h4>Source documents</h4>
            {docs.length ? (
              docs.map((d) => (
                <div key={d.id} className="context-doc">
                  <FileText size={15} />
                  <span>
                    {d.name}
                    <small>{d.characters.toLocaleString()} characters</small>
                  </span>
                </div>
              ))
            ) : (
              <p className="muted">No source files attached.</p>
            )}
            <button className="textbutton" onClick={() => go("deals", deal.id)}>
              <Upload size={13} /> Manage documents
            </button>
          </div>
          <div className="context-block">
            <h4>Risks and assumptions</h4>
            {draft.risks.length ? (
              <ul>
                {draft.risks.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            ) : (
              <p className="muted">
                No risks recorded. Confirm scope and dependencies before
                approval.
              </p>
            )}
          </div>
          <div className="context-block">
            <h4>Approval checklist</h4>
            {[...sections, ...["Pricing", "Timeline"]].map((s) => {
              const completed =
                s === "Pricing"
                  ? draft.pricing.length > 0
                  : s === "Timeline"
                    ? draft.milestones.length > 0
                    : !!draft.sections[s as Section].trim();
              return (
                <div className="checkline" key={s}>
                  <CheckCircle2
                    size={15}
                    className={completed ? "success-text" : "muted"}
                  />
                  {s}
                </div>
              );
            })}
          </div>
        </aside>
      </div>
      {room && (
        <Dialog title="DealRoom published" onClose={() => setRoom(null)}>
          <div className="section-body stacked">
            <p>
              Share this private link with {deal.client}. Anyone with the link
              can view and respond.
            </p>
            <input
              readOnly
              aria-label="Client link"
              value={roomLink(room.token)}
            />
            <div className="actions">
              <CopyButton value={roomLink(room.token)} />
              <a
                className="btn secondary"
                target="_blank"
                rel="noreferrer"
                href={roomLink(room.token)}
              >
                Open DealRoom <ExternalLink size={16} />
              </a>
            </div>
          </div>
        </Dialog>
      )}
      {versions && (
        <Dialog
          title="Proposal version history"
          onClose={() => setVersions(null)}
        >
          <div className="section-body">
            <Panel title="Saved revisions">
              {versions.map((v) => (
                <button
                  key={v.version}
                  className="version-row"
                  onClick={() => setHistoryVersion(v.version)}
                >
                  <strong>Version {v.version}</strong>
                  <span>{dateLabel(v.created_at)}</span>
                  <span>{money(v.snapshot.total_cents)}</span>
                </button>
              ))}
            </Panel>
            {historyVersion && (
              <div className="version-preview">
                <h3>Version {historyVersion} · executive summary</h3>
                <p>
                  {versions.find((v) => v.version === historyVersion)?.snapshot
                    .sections["Executive summary"] || "Empty section"}
                </p>
              </div>
            )}
          </div>
        </Dialog>
      )}
    </>
  );
}
