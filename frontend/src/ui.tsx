import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  ChevronRight,
  AlertCircle,
  Check,
  LoaderCircle,
  X,
  FileText,
} from "lucide-react";
import type { Deal, Proposal, Overview } from "./types";
export const money = (cents: number, currency = "USD") =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: cents % 100 ? 2 : 0,
  }).format(cents / 100);
export const dateLabel = (date: string) =>
  date
    ? new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
      }).format(new Date(date.length === 10 ? date + "T12:00:00" : date))
    : "—";
export const statusClass = (s: string) => s.toLowerCase().replaceAll(" ", "-");
export const err = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Please try again.";
export function Status({ value }: { value: string }) {
  return (
    <span className={"status " + statusClass(value)}>
      <i />
      {value}
    </span>
  );
}
export function Logo() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path d="M4 4h8l8 8-8 8H4V4Z" stroke="currentColor" strokeWidth="2" />
          <path d="M9 8h3l4 4-4 4H9V8Z" fill="currentColor" />
        </svg>
      </span>
      <span>
        DealForge<span className="brand-period">.</span>
      </span>
    </div>
  );
}
export function Btn({
  children,
  onClick,
  variant = "secondary",
  disabled = false,
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger" | "ghost";
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  return (
    <button
      type={type}
      className={"btn " + variant}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
export function ErrorBox({ message }: { message: string }) {
  return message ? (
    <div className="errorbox" role="alert">
      <AlertCircle size={17} />
      <span>{message}</span>
    </div>
  ) : null;
}
export function Empty({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <FileText size={24} />
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function Loading() {
  return (
    <div className="loading">
      <LoaderCircle className="spin" size={20} /> Loading workspace…
    </div>
  );
}
export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="pagehead">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      <div className="actions">{actions}</div>
    </div>
  );
}
export function Panel({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}
export function LinkButton({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <button className="textbutton" onClick={onClick}>
      {label}
      <ArrowRight size={14} />
    </button>
  );
}
export function ProposalTable({
  items,
  deals,
  open,
}: {
  items: Proposal[];
  deals: Deal[];
  open: (id: number) => void;
}) {
  return items.length ? (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Proposal</th>
            <th>Client</th>
            <th>Status</th>
            <th className="right">Value</th>
            <th>Updated</th>
            <th>
              <span className="sr-only">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((p) => (
            <tr key={p.id}>
              <td>
                <button className="table-name" onClick={() => open(p.id)}>
                  <span className="table-icon">
                    <FileText size={16} />
                  </span>
                  <span>
                    {p.title}
                    <small>
                      PR-{String(p.id).padStart(4, "0")} · v{p.version}
                    </small>
                  </span>
                </button>
              </td>
              <td>{deals.find((d) => d.id === p.deal_id)?.client || "—"}</td>
              <td>
                <Status value={p.status} />
              </td>
              <td className="right number">{money(p.total_cents)}</td>
              <td className="muted">{dateLabel(p.updated_at)}</td>
              <td>
                <button
                  className="icon-btn"
                  aria-label={"Open " + p.title}
                  onClick={() => open(p.id)}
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
      title="No proposals found"
      description="Create a deal and draft its first proposal."
    />
  );
}
export function Pipeline({ overview }: { overview: Overview }) {
  const data = overview.pipeline.filter(
    (p) => !["Won", "Lost"].includes(p.stage),
  );
  const max = Math.max(1, ...data.map((p) => p.value_cents));
  return (
    <div className="pipeline">
      {data.map((p, i) => (
        <div className="pipeline-row" key={p.stage}>
          <div className="stage-name">
            <span className={"stage-dot s" + i} />
            <strong>{p.stage}</strong>
            <small>
              {p.count} {p.count === 1 ? "deal" : "deals"}
            </small>
          </div>
          <div className="bar-track">
            <div
              className={"bar s" + i}
              style={{ width: (p.value_cents / max) * 100 + "%" }}
            />
          </div>
          <strong className="number">{money(p.value_cents)}</strong>
        </div>
      ))}
    </div>
  );
}
export function Dialog({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const focusable = () =>
      Array.from(
        dialog.current?.querySelectorAll<HTMLElement>(
          "button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]",
        ) ?? [],
      );
    focusable()[0]?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
      if (e.key === "Tab") {
        const items = focusable();
        if (!items.length) return;
        const first = items[0],
          last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.removeEventListener("keydown", handler);
      previous?.focus();
    };
  }, []);
  return (
    <div className="overlay" onClick={onClose}>
      <section
        ref={dialog}
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <header>
          <h2>{title}</h2>
          <button className="icon-btn" aria-label="Close" onClick={onClose}>
            <X size={20} />
          </button>
        </header>
        {children}
      </section>
    </div>
  );
}
export function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  return (
    <div className="copy-control">
      <Btn
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
          } catch {
            setError("Copy failed. Select and copy the link manually.");
          }
        }}
      >
        {copied ? (
          <>
            <Check size={16} /> Copied
          </>
        ) : (
          "Copy client link"
        )}
      </Btn>
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
export function roomLink(token: string) {
  return window.location.origin + "/room/" + token;
}
