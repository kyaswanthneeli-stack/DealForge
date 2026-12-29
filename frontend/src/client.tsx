import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  CheckCircle2,
  FileText,
  Clock3,
  MessageSquare,
} from "lucide-react";
import { api, post } from "./api";
import { Btn, Logo, Status, ErrorBox, Loading, money, err, Dialog } from "./ui";
import { Thread } from "./pages";
import { sections, type PublicRoom } from "./types";

export function ClientRoom({ token }: { token: string }) {
  const [data, setData] = useState<PublicRoom>();
  const [name, setName] = useState("");
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [decision, setDecision] = useState<
    "Accepted" | "Rejected" | "Changes requested" | null
  >(null);
  const [note, setNote] = useState("");
  async function load() {
    try {
      setData(await api<PublicRoom>("/public/" + token));
      setError("");
    } catch (e) {
      setError(err(e));
    }
  }
  useEffect(() => {
    void load();
  }, [token]);
  async function send(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await post("/public/" + token + "/messages", { name, body });
      setBody("");
      await load();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function decide(e: FormEvent) {
    e.preventDefault();
    if (!decision) return;
    setBusy(true);
    setError("");
    try {
      await post("/public/" + token + "/decision", { name, decision, note });
      setDecision(null);
      setNote("");
      await load();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  if (!data)
    return (
      <div className="client-loading">
        <Logo />
        {error ? <ErrorBox message={error} /> : <Loading />}
        <Btn onClick={() => void load()}>Refresh</Btn>
      </div>
    );
  const p = data.snapshot;
  return (
    <div className="client-shell">
      <header className="client-top">
        <Logo />
        <span>PRIVATE PROPOSAL</span>
        <Status value={data.status} />
      </header>
      <div className="client-layout">
        <nav className="client-index">
          <span>PREPARED FOR</span>
          <strong>{p.client}</strong>
          <hr />
          {[
            ...sections,
            "Investment",
            "Project milestones",
            "Documents",
            "Questions",
          ].map((s) => (
            <a key={s} href={"#" + s.replaceAll(" ", "-")}>
              {s}
            </a>
          ))}
          <hr />
          <small>Prepared by {p.company}</small>
        </nav>
        <main className="client-document">
          <div className="client-cover">
            <div className="client-kicker">
              <FileText size={17} /> BUSINESS PROPOSAL / v{p.version}
            </div>
            <h1>{p.title}</h1>
            <p>
              Prepared for <strong>{p.client}</strong> by {p.company}.
            </p>
            <div className="client-cover-summary">
              <div>
                <span>Proposed investment</span>
                <strong>{money(p.total_cents, p.currency)}</strong>
              </div>
              <div>
                <span>Milestones</span>
                <strong>{p.milestones.length}</strong>
              </div>
              <div>
                <span>Proposal version</span>
                <strong>{p.version}</strong>
              </div>
            </div>
          </div>
          <ErrorBox message={error} />
          {sections.map((s, i) => (
            <section
              className="client-section"
              id={s.replaceAll(" ", "-")}
              key={s}
            >
              <span className="section-number">
                {String(i + 1).padStart(2, "0")}
              </span>
              <h2>{s}</h2>
              <p className="prose">{p.sections[s]}</p>
            </section>
          ))}
          <section className="client-section" id="Investment">
            <h2>Investment</h2>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Quantity</th>
                    <th className="right">Unit price</th>
                    <th className="right">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {p.pricing.map((item, i) => (
                    <tr key={i}>
                      <td>{item.name}</td>
                      <td>{item.quantity}</td>
                      <td className="right">
                        {money(item.unit_cents, p.currency)}
                      </td>
                      <td className="right number">
                        {money(item.quantity * item.unit_cents, p.currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="doc-total">
              <span>Total investment</span>
              <strong>{money(p.total_cents, p.currency)}</strong>
            </div>
          </section>
          <section className="client-section" id="Project-milestones">
            <h2>Project milestones</h2>
            {p.milestones.map((m, i) => (
              <div className="client-milestone" key={i}>
                <span className="milestone-number">{i + 1}</span>
                <div>
                  <h3>{m.name}</h3>
                  <p>{m.description}</p>
                </div>
                <span className="muted">
                  <Clock3 size={15} /> {m.duration}
                </span>
              </div>
            ))}
          </section>
          <section className="client-section" id="Documents">
            <h2>Supporting documents</h2>
            {p.documents.length ? (
              p.documents.map((d) => (
                <a
                  className="document-row"
                  key={d.id}
                  href={"/api/public/" + token + "/documents/" + d.id}
                >
                  <FileText size={16} />
                  <span>{d.name}</span>
                  <ArrowRight size={15} />
                </a>
              ))
            ) : (
              <p className="muted">
                No supporting documents are shared with this proposal.
              </p>
            )}
          </section>
          <section className="client-section" id="Questions">
            <h2>
              <MessageSquare size={22} /> Client questions
            </h2>
            <Thread messages={data.messages} />
            <form className="form client-form" onSubmit={send}>
              <label>
                Your name
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label>
                Question or comment
                <textarea
                  required
                  rows={3}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                />
              </label>
              <Btn type="submit" variant="primary" disabled={busy}>
                Send question
              </Btn>
            </form>
          </section>
          <section className="client-decision">
            <h2>
              {data.status === "Published"
                ? "Ready to move forward?"
                : "Proposal response recorded"}
            </h2>
            <p>
              {data.status === "Published"
                ? "Review the proposal and let the delivery team know your decision."
                : "This proposal is currently " +
                  data.status.toLowerCase() +
                  "."}
            </p>
            {data.status === "Published" ? (
              <div className="actions wrap">
                <Btn variant="primary" onClick={() => setDecision("Accepted")}>
                  Accept proposal <ArrowRight size={16} />
                </Btn>
                <Btn onClick={() => setDecision("Changes requested")}>
                  Request changes
                </Btn>
                <Btn variant="danger" onClick={() => setDecision("Rejected")}>
                  Reject proposal
                </Btn>
              </div>
            ) : (
              <Status value={data.status} />
            )}
          </section>
          <footer className="client-footer">
            {p.company} · Confidential proposal
          </footer>
        </main>
        <aside className="client-summary">
          <div className="client-summary-inner">
            <h3>Proposal summary</h3>
            <span>Prepared for</span>
            <strong>{p.client}</strong>
            <span>Total investment</span>
            <strong className="client-total">
              {money(p.total_cents, p.currency)}
            </strong>
            <span>Current status</span>
            <Status value={data.status} />
            {data.status === "Published" && (
              <>
                <Btn variant="primary" onClick={() => setDecision("Accepted")}>
                  <CheckCircle2 size={17} /> Accept proposal
                </Btn>
                <a href="#Questions" className="textbutton">
                  Ask a question <ArrowRight size={14} />
                </a>
              </>
            )}
          </div>
        </aside>
      </div>
      {decision && (
        <Dialog
          title={
            decision === "Accepted"
              ? "Accept proposal"
              : decision === "Rejected"
                ? "Reject proposal"
                : "Request changes"
          }
          onClose={() => setDecision(null)}
        >
          <form className="form" onSubmit={decide}>
            <p>This response will be recorded and shared with {p.company}.</p>
            <ErrorBox message={error} />
            <label>
              Your full name
              <input
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label>
              Note (optional)
              <textarea
                rows={4}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
            <div className="actions">
              <Btn
                type="submit"
                variant={decision === "Rejected" ? "danger" : "primary"}
                disabled={busy}
              >
                {busy ? "Submitting…" : "Confirm response"}
              </Btn>
              <Btn onClick={() => setDecision(null)}>Cancel</Btn>
            </div>
          </form>
        </Dialog>
      )}
    </div>
  );
}
