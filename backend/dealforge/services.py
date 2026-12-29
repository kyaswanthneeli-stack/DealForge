from sqlalchemy import select
from sqlalchemy.orm import Session
from fastapi import HTTPException

from .models import Activity, Deal, Proposal, ProposalVersion, Room
from .schemas import SECTION_KEYS


def iso(value):
    return value.isoformat() if value else None


def deal_dict(deal: Deal):
    return {
        k: getattr(deal, k) for k in ("id", "title", "client", "contact", "stage", "value_cents", "requirements", "due")
    } | {"updated_at": iso(deal.updated_at)}


def total(pricing):
    return sum(p["quantity"] * p["unit_cents"] for p in pricing)


def proposal_dict(proposal: Proposal):
    return {
        k: getattr(proposal, k)
        for k in ("id", "deal_id", "title", "status", "sections", "pricing", "milestones", "risks", "version")
    } | {"total_cents": total(proposal.pricing), "updated_at": iso(proposal.updated_at)}


def snapshot(proposal, deal, workspace, docs):
    content = proposal_dict(proposal)
    content.pop("risks", None)
    return content | {
        "client": deal.client,
        "company": workspace.name,
        "currency": workspace.currency,
        "documents": [{"id": d.id, "name": d.name} for d in docs if d.share_with_client],
    }


def add_version(db, proposal):
    db.add(ProposalVersion(proposal_id=proposal.id, version=proposal.version, snapshot=proposal_dict(proposal)))


def record(db, deal, kind, detail):
    db.add(Activity(workspace_id=deal.workspace_id, deal_id=deal.id, kind=kind, detail=detail))


def owned_deal(db: Session, workspace_id: int, deal_id: int):
    deal = db.scalar(select(Deal).where(Deal.id == deal_id, Deal.workspace_id == workspace_id))
    if not deal:
        raise HTTPException(404, "Deal not found.")
    return deal


def owned_proposal(db, workspace_id, proposal_id, lock=False):
    query = select(Proposal).join(Deal).where(Proposal.id == proposal_id, Deal.workspace_id == workspace_id)
    if lock:
        query = query.with_for_update()
    proposal = db.scalar(query)
    if not proposal:
        raise HTTPException(404, "Proposal not found.")
    return proposal


def editable(proposal):
    if proposal.status not in ("Draft", "Changes requested"):
        raise HTTPException(409, "Return this proposal to draft before editing.")


def room_for(db, workspace_id, room_id):
    room = db.scalar(
        select(Room).join(Proposal).join(Deal).where(Room.id == room_id, Deal.workspace_id == workspace_id)
    )
    if room is None:
        raise HTTPException(404, "DealRoom not found.")
    return room


def new_proposal(db, deal):
    proposal = Proposal(
        deal_id=deal.id, title=deal.title, sections={k: "" for k in SECTION_KEYS}, pricing=[], milestones=[], risks=[]
    )
    db.add(proposal)
    db.flush()
    add_version(db, proposal)
    record(db, deal, "proposal", "Draft proposal created")
    return proposal
