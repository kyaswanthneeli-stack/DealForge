import logging
import time
from datetime import timezone
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select, update

from .database import SessionLocal
from .model_client import ModelRequestError, request_model
from .models import Deal, Document, Proposal, WorkflowRun, Workspace, now
from .schemas import ProposalContent
from .proposal_drafting import prepare_draft
from .services import add_version, editable, new_proposal, record, total
from .usage import release_generation

log = logging.getLogger(__name__)
WORKFLOW_BUDGET_SECONDS = 90.0
MAX_ATTEMPTS = 5
ATTEMPT_BUDGET_SECONDS = 13.0
_sleep = time.sleep


_BACKOFF_SECONDS = (2.0, 4.0, 8.0, 15.0)


def _backoff_seconds(attempt: int, retry_after: float | None) -> float:
    """Backoff 2s, 4s, 8s, 15s, honouring a provider Retry-After hint (capped at 60s)."""
    base = _BACKOFF_SECONDS[min(attempt, len(_BACKOFF_SECONDS)) - 1]
    return max(base, min(retry_after or 0.0, 60.0))


class State(TypedDict, total=False):
    evidence: str
    content: ProposalContent
    risks: list[str]


def run_workflow(run_id: int):
    started = time.monotonic()
    with SessionLocal() as db:
        claimed = db.execute(
            update(WorkflowRun)
            .where(WorkflowRun.id == run_id, WorkflowRun.status == "Queued")
            .values(status="Running")
            .returning(WorkflowRun.id)
        ).scalar_one_or_none()
        if claimed is None:
            db.rollback()
            return
        db.commit()
        run = db.get(WorkflowRun, run_id)
        queued_at = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
        queue_seconds = max(0.0, (now() - queued_at).total_seconds())
        deadline = started + WORKFLOW_BUDGET_SECONDS - queue_seconds

        def elapsed_ms():
            return round((time.monotonic() - started + queue_seconds) * 1000)

        deal = db.get(Deal, run.deal_id)
        existing = db.get(Proposal, run.proposal_id) if run.proposal_id else None
        initial_version = existing.version if existing else None
        budget = deal.value_cents
        currency = db.get(Workspace, deal.workspace_id).currency

        def tracked(name, operation):
            def execute(state):
                begin = time.monotonic()
                status = "Completed"
                summary = ""
                try:
                    result, summary = operation(state)
                    return result
                except Exception as exc:
                    db.rollback()
                    status = "Failed"
                    summary = (
                        str(exc)[:300] if isinstance(exc, RuntimeError) else "Step failed validation or persistence."
                    )
                    raise
                finally:
                    run.events = [
                        *run.events,
                        {
                            "name": name,
                            "status": status,
                            "duration_ms": round((time.monotonic() - begin) * 1000),
                            "summary": summary,
                        },
                    ]
                    db.commit()

            return execute

        def gather(_state):
            docs = db.scalars(select(Document).where(Document.deal_id == deal.id)).all()
            evidence = (
                f"Proposed investment: {budget} minor units ({currency}); the application allocates the exact budget.\n"
                f"Client: {deal.client}\nDeal: {deal.title}\nRequirements:\n{deal.requirements}\n"
            )
            for document in docs:
                evidence += f"\nSource: {document.name}\n{document.text[:20000]}"
            if not deal.requirements.strip() and not docs:
                raise RuntimeError("Add requirements or upload a document before generating.")
            return {"evidence": evidence[:100000]}, f"Collected requirements and {len(docs)} document(s)."

        def draft(state):
            for attempt in range(1, MAX_ATTEMPTS + 1):
                remaining = deadline - time.monotonic()
                if remaining < 0.6:
                    break
                begin = time.monotonic()
                try:
                    data = request_model(state["evidence"], run.section, timeout=min(remaining, ATTEMPT_BUDGET_SECONDS))
                    try:
                        content = ProposalContent.model_validate(prepare_draft(data, deal.title, budget, run.section))
                        risks = data.get("risks", [])
                        if not isinstance(risks, list) or any(not isinstance(r, str) for r in risks):
                            raise ValueError()
                    except (ValueError, TypeError, AttributeError):
                        raise ModelRequestError("Proposal service returned invalid proposal content.") from None
                    if time.monotonic() >= deadline:
                        raise ModelRequestError("Proposal response exceeded the generation deadline.", retryable=False)
                    return {
                        "content": content,
                        "risks": [r[:1000] for r in risks[:20]],
                    }, f"Received valid structured content on attempt {attempt}."
                except ModelRequestError as exc:
                    backoff = _backoff_seconds(attempt, exc.retry_after)
                    # Retry only if the backoff still leaves a meaningful attempt budget.
                    may_retry = (
                        exc.retryable
                        and attempt < MAX_ATTEMPTS
                        and deadline - time.monotonic() > backoff + 2.0
                    )
                    run.events = [
                        *run.events,
                        {
                            "name": f"Provider attempt {attempt}",
                            "status": "Failed",
                            "duration_ms": round((time.monotonic() - begin) * 1000),
                            "summary": f"{exc} " + ("Retrying automatically." if may_retry else "No further retries."),
                        },
                    ]
                    db.commit()
                    if not may_retry:
                        raise RuntimeError(f"{exc} No generation allowance was used.") from None
                    _sleep(backoff)
            raise RuntimeError("Proposal generation timed out. No generation allowance was used.")

        def validate(state):
            content = state["content"]
            pricing = content.model_dump()["pricing"]
            if not run.section and (
                not pricing or any(p["unit_cents"] <= 0 for p in pricing) or total(pricing) != budget
            ):
                raise RuntimeError("Pricing did not match the saved deal value.")
            return {}, (
                "Validated client-ready sections and preserved existing pricing."
                if run.section
                else f"Validated {len(pricing)} positive line items totaling {budget / 100:,.2f} {currency}."
            )

        def save(state):
            if time.monotonic() >= deadline:
                raise RuntimeError("Generation took too long to save. No generation allowance was used.")
            content = state["content"]
            db.refresh(deal, with_for_update=True)
            if not run.section and deal.value_cents != budget:
                raise RuntimeError("Deal value changed during generation. Generate again using the updated value.")
            proposal = existing
            if proposal:
                db.refresh(proposal, with_for_update=True)
                editable(proposal)
                if proposal.version != initial_version:
                    raise RuntimeError("Proposal changed during generation. Review the latest version and retry.")
            else:
                proposal = new_proposal(db, deal)
            if run.section:
                proposal.sections = {**proposal.sections, run.section: content.sections[run.section]}
            else:
                for key, value in content.model_dump().items():
                    setattr(proposal, key, value)
                proposal.risks = state["risks"]
            proposal.version += 1
            add_version(db, proposal)
            run.proposal_id = proposal.id
            deal.stage = "Proposal"
            record(db, deal, "workflow", "Proposal generation completed")
            # Saving the proposal, marking completion and retaining quota are one transaction.
            run.status = "Completed"
            run.duration_ms = elapsed_ms()
            return {}, f"Saved proposal version {proposal.version}."

        graph = StateGraph(State)
        for key, name, operation in [
            ("collect", "Document and requirements", gather),
            ("draft", "Proposal drafting", draft),
            ("validate", "Schema and pricing validation", validate),
            ("save", "Version persistence", save),
        ]:
            graph.add_node(key, tracked(name, operation))
        graph.add_edge(START, "collect")
        graph.add_edge("collect", "draft")
        graph.add_edge("draft", "validate")
        graph.add_edge("validate", "save")
        graph.add_edge("save", END)
        try:
            graph.compile().invoke({})
        except Exception as exc:
            db.rollback()
            log.warning("Workflow %s failed (%s)", run_id, type(exc).__name__)
            db.refresh(run, with_for_update=True)
            if run.status == "Completed":
                return
            release_generation(db, run, deal.workspace_id)
            run.status = "Failed"
            run.error = (
                str(exc)[:300]
                if isinstance(exc, RuntimeError)
                else "Workflow could not complete. Check the execution details and retry."
            )
            run.duration_ms = elapsed_ms()
            db.commit()
