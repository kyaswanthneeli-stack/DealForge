import secrets
from pathlib import Path
from urllib.parse import quote
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, File, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .accounts import router as account_router, user_info
from .auth import current_user, demo_expired
from .config import settings
from .database import db_session
from .documents import MAX_UPLOAD, extract
from .models import (
    Activity,
    Deal,
    Document,
    Message,
    Proposal,
    ProposalVersion,
    Room,
    User,
    WorkflowRun,
    Workspace,
    now,
)
from .schemas import (
    DealInput,
    Decision,
    GenerateInput,
    MessageInput,
    ProposalCreate,
    ProposalUpdate,
    WorkspaceUpdate,
    UserInfo,
)
from .services import (
    add_version,
    deal_dict,
    editable,
    iso,
    new_proposal,
    owned_deal,
    owned_proposal,
    proposal_dict,
    record,
    room_for,
    snapshot,
    total,
)
from .schemas import (
    DealOutput,
    ProposalOutput,
    DocumentOutput,
    WorkflowOutput,
    RoomOutput,
    PublicRoomOutput,
    MessageOutput,
)
from .workflow import run_workflow
from .usage import consume, generation_usage, period_keys, recover_stale_generations, reserve_generation

router = APIRouter(prefix="/api")

router.include_router(account_router)


@router.get("/health")
def health(db: Session = Depends(db_session)):
    db.execute(select(1))
    return {"status": "ok"}


@router.get("/config")
def config():
    cfg = settings()
    return {"demo": cfg.demo_seed, "registration": cfg.public_registration, "public_demo": cfg.public_demo}


@router.get("/me", response_model=UserInfo)
def me(user: User = Depends(current_user), db: Session = Depends(db_session)):
    return user_info(db, user)


@router.patch("/workspace", response_model=UserInfo)
def change_workspace(payload: WorkspaceUpdate, user: User = Depends(current_user), db: Session = Depends(db_session)):
    db.get(Workspace, user.workspace_id).name = payload.name
    db.commit()
    return user_info(db, user)


def workspace_deals(db, user):
    return db.scalars(select(Deal).where(Deal.workspace_id == user.workspace_id).order_by(Deal.updated_at.desc())).all()


def workspace_proposals(db, user):
    return db.scalars(
        select(Proposal).join(Deal).where(Deal.workspace_id == user.workspace_id).order_by(Proposal.updated_at.desc())
    ).all()


@router.get("/deals", response_model=list[DealOutput])
def deals(user: User = Depends(current_user), db: Session = Depends(db_session)):
    return [deal_dict(d) for d in workspace_deals(db, user)]


@router.post("/deals", status_code=201, response_model=DealOutput)
def create_deal(payload: DealInput, user: User = Depends(current_user), db: Session = Depends(db_session)):
    workspace = db.get(Workspace, user.workspace_id)
    if workspace.demo_expires_at is not None:
        _, day, _ = period_keys()
        consume(db, f"demo-deals:{workspace.id}", day, 10, "This demo has reached its deal creation limit.")
    deal = Deal(workspace_id=user.workspace_id, **payload.model_dump())
    db.add(deal)
    db.flush()
    record(db, deal, "deal", "Deal created")
    db.commit()
    return deal_dict(deal)


@router.put("/deals/{deal_id}", response_model=DealOutput)
def update_deal(
    deal_id: int, payload: DealInput, user: User = Depends(current_user), db: Session = Depends(db_session)
):
    deal = owned_deal(db, user.workspace_id, deal_id)
    for key, value in payload.model_dump().items():
        setattr(deal, key, value)
    record(db, deal, "deal", "Deal details updated")
    db.commit()
    return deal_dict(deal)


@router.get("/deals/{deal_id}/documents", response_model=list[DocumentOutput])
def documents(deal_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    owned_deal(db, user.workspace_id, deal_id)
    return [
        {
            "id": d.id,
            "name": d.name,
            "characters": len(d.text),
            "share_with_client": d.share_with_client,
            "created_at": iso(d.created_at),
        }
        for d in db.scalars(select(Document).where(Document.deal_id == deal_id)).all()
    ]


@router.post("/deals/{deal_id}/documents", status_code=201, response_model=DocumentOutput)
async def upload(
    deal_id: int, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(db_session)
):
    deal = owned_deal(db, user.workspace_id, deal_id)
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "Documents must be 10 MB or smaller.")
    workspace = db.get(Workspace, user.workspace_id)
    if workspace.demo_expires_at is not None and len(content) > 2 * 1024 * 1024:
        raise HTTPException(413, "Demo uploads must be 2 MB or smaller.")
    _, day, _ = period_keys()
    consume(
        db, "uploads:global", day, 25 * 1024 * 1024, "The daily upload capacity has been reached.", max(1, len(content))
    )
    consume(
        db,
        f"uploads:workspace:{workspace.id}",
        "all",
        10 * 1024 * 1024 if workspace.demo_expires_at else 40 * 1024 * 1024,
        "This workspace has reached its document storage limit.",
        max(1, len(content)),
    )
    consume(
        db,
        "uploads:global",
        "all",
        200 * 1024 * 1024,
        "The application's document storage capacity has been reached.",
        max(1, len(content)),
    )
    name = Path(file.filename or "document").name[:255]
    parsed, mime = extract(name, content)
    doc = Document(deal_id=deal.id, name=name, text=parsed, content=content, content_type=mime)
    db.add(doc)
    record(db, deal, "document", f"Uploaded {name[:160]}")
    db.commit()
    return {
        "id": doc.id,
        "name": doc.name,
        "characters": len(doc.text),
        "share_with_client": doc.share_with_client,
        "created_at": iso(doc.created_at),
    }


def download_response(doc):
    return Response(
        doc.content,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(doc.name),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/documents/{doc_id}/share", response_model=DocumentOutput)
def share_document(doc_id: int, shared: bool, user: User = Depends(current_user), db: Session = Depends(db_session)):
    doc = db.scalar(select(Document).join(Deal).where(Document.id == doc_id, Deal.workspace_id == user.workspace_id))
    if not doc:
        raise HTTPException(404, "Document not found.")
    doc.share_with_client = shared
    db.commit()
    return {
        "id": doc.id,
        "name": doc.name,
        "characters": len(doc.text),
        "share_with_client": doc.share_with_client,
        "created_at": iso(doc.created_at),
    }


@router.get("/documents/{doc_id}")
def download(doc_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    doc = db.scalar(select(Document).join(Deal).where(Document.id == doc_id, Deal.workspace_id == user.workspace_id))
    if not doc:
        raise HTTPException(404, "Document not found.")
    return download_response(doc)


@router.get("/proposals", response_model=list[ProposalOutput])
def proposals(user: User = Depends(current_user), db: Session = Depends(db_session)):
    return [proposal_dict(p) for p in workspace_proposals(db, user)]


@router.post("/proposals", status_code=201, response_model=ProposalOutput)
def create_proposal(payload: ProposalCreate, user: User = Depends(current_user), db: Session = Depends(db_session)):
    deal = owned_deal(db, user.workspace_id, payload.deal_id)
    proposal = new_proposal(db, deal)
    deal.stage = "Proposal"
    db.commit()
    return proposal_dict(proposal)


@router.put("/proposals/{proposal_id}", response_model=ProposalOutput)
def update_proposal(
    proposal_id: int, payload: ProposalUpdate, user: User = Depends(current_user), db: Session = Depends(db_session)
):
    proposal = owned_proposal(db, user.workspace_id, proposal_id, lock=True)
    editable(proposal)
    values = payload.model_dump(exclude={"version"})
    result = db.execute(
        update(Proposal)
        .where(
            Proposal.id == proposal.id,
            Proposal.version == payload.version,
            Proposal.status.in_(["Draft", "Changes requested"]),
        )
        .values(**values, version=payload.version + 1, updated_at=now())
    )
    if result.rowcount != 1:
        raise HTTPException(409, "Someone changed this proposal. Reload before saving.")
    db.refresh(proposal)
    add_version(db, proposal)
    db.commit()
    return proposal_dict(proposal)


@router.get("/proposals/{proposal_id}/versions")
def versions(proposal_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    owned_proposal(db, user.workspace_id, proposal_id)
    return [
        {"version": v.version, "created_at": iso(v.created_at), "snapshot": v.snapshot}
        for v in db.scalars(
            select(ProposalVersion)
            .where(ProposalVersion.proposal_id == proposal_id)
            .order_by(ProposalVersion.version.desc())
        ).all()
    ]


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalOutput)
def approve(proposal_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    p = owned_proposal(db, user.workspace_id, proposal_id, lock=True)
    editable(p)
    if any(not s.strip() for s in p.sections.values()) or not p.pricing or not p.milestones:
        raise HTTPException(422, "Complete all sections, itemized pricing and milestones before approval.")
    if total(p.pricing) <= 0 or any(item["unit_cents"] <= 0 for item in p.pricing):
        raise HTTPException(422, "Enter positive prices for every line item before approval.")
    p.status = "Approved"
    record(db, db.get(Deal, p.deal_id), "proposal", "Proposal approved")
    db.commit()
    return proposal_dict(p)


@router.post("/proposals/{proposal_id}/draft", response_model=ProposalOutput)
def return_to_draft(proposal_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    p = owned_proposal(db, user.workspace_id, proposal_id, lock=True)
    if p.status not in ("Approved", "Changes requested"):
        raise HTTPException(409, "Only approved or returned proposals can be reopened.")
    p.status = "Draft"
    db.commit()
    return proposal_dict(p)


def room_dict(room):
    return {
        "id": room.id,
        "proposal_id": room.proposal_id,
        "token": room.token,
        "status": room.status,
        "created_at": iso(room.created_at),
        "decided_at": iso(room.decided_at),
        "snapshot": room.snapshot,
    }


@router.post("/proposals/{proposal_id}/publish", response_model=RoomOutput)
def publish(proposal_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    p = owned_proposal(db, user.workspace_id, proposal_id, lock=True)
    if p.status != "Approved":
        raise HTTPException(409, "Approve the proposal first.")
    if total(p.pricing) <= 0 or any(item["unit_cents"] <= 0 for item in p.pricing):
        raise HTTPException(422, "Return the proposal to draft and correct the pricing before publishing.")
    deal = db.get(Deal, p.deal_id)
    docs = db.scalars(select(Document).where(Document.deal_id == deal.id)).all()
    room = db.scalar(select(Room).where(Room.proposal_id == p.id))
    if room and room.status not in ("Changes requested",):
        raise HTTPException(409, "A final or active DealRoom already exists.")
    p.status = "Published"
    content = snapshot(p, deal, db.get(Workspace, user.workspace_id), docs)
    if room:
        room.snapshot = content
        room.status = "Published"
        room.decided_at = None
    else:
        room = Room(proposal_id=p.id, token=secrets.token_urlsafe(32), snapshot=content)
        db.add(room)
    deal.stage = "Negotiation"
    deal.value_cents = total(p.pricing)
    record(db, deal, "room", "Client DealRoom published")
    db.commit()
    return room_dict(room)


@router.get("/rooms", response_model=list[RoomOutput])
def rooms(user: User = Depends(current_user), db: Session = Depends(db_session)):
    return [
        room_dict(r)
        for r in db.scalars(
            select(Room)
            .join(Proposal)
            .join(Deal)
            .where(Deal.workspace_id == user.workspace_id)
            .order_by(Room.created_at.desc())
        ).all()
    ]


def get_public_room(token, db, lock=False):
    query = select(Room).where(Room.token == token)
    if lock:
        query = query.with_for_update()
    room = db.scalar(query)
    if not room:
        raise HTTPException(404, "This DealRoom is not available. Ask your contact for a valid link.")
    workspace = db.get(Workspace, db.get(Deal, db.get(Proposal, room.proposal_id).deal_id).workspace_id)
    if demo_expired(workspace):
        raise HTTPException(404, "This demo DealRoom has expired.")
    return room


def messages_for(db, room):
    return [
        {"id": m.id, "author": m.author, "side": m.side, "body": m.body, "created_at": iso(m.created_at)}
        for m in db.scalars(select(Message).where(Message.room_id == room.id).order_by(Message.id)).all()
    ]


@router.get("/public/{token}", response_model=PublicRoomOutput)
def public_room(token: str, db: Session = Depends(db_session)):
    room = get_public_room(token, db)
    return {
        "status": room.status,
        "snapshot": room.snapshot,
        "messages": messages_for(db, room),
        "decided_at": iso(room.decided_at),
    }


@router.get("/public/{token}/documents/{doc_id}")
def public_document(token: str, doc_id: int, db: Session = Depends(db_session)):
    room = get_public_room(token, db)
    if doc_id not in [d["id"] for d in room.snapshot.get("documents", [])]:
        raise HTTPException(404, "Document not shared with this proposal.")
    doc = db.get(Document, doc_id)
    if not doc or not doc.share_with_client:
        raise HTTPException(404, "Document is no longer shared.")
    return download_response(doc)


@router.post("/public/{token}/decision")
def decision(token: str, payload: Decision, db: Session = Depends(db_session)):
    room = get_public_room(token, db, lock=True)
    result = db.execute(
        update(Room)
        .where(Room.id == room.id, Room.status == "Published")
        .values(status=payload.decision, decided_at=now())
    )
    if result.rowcount != 1:
        raise HTTPException(409, "This proposal is no longer open for a decision.")
    p = db.get(Proposal, room.proposal_id)
    p.status = payload.decision
    deal = db.get(Deal, p.deal_id)
    deal.stage = {"Accepted": "Won", "Rejected": "Lost", "Changes requested": "Negotiation"}[payload.decision]
    db.add(
        Message(
            room_id=room.id,
            author=payload.name,
            side="client",
            body=payload.decision + (": " + payload.note if payload.note else ""),
        )
    )
    record(db, deal, "client", f"{payload.name} · {payload.decision}")
    db.commit()
    return {"status": payload.decision}


@router.post("/public/{token}/messages", status_code=201, response_model=list[MessageOutput])
def client_message(token: str, payload: MessageInput, db: Session = Depends(db_session)):
    room = get_public_room(token, db)
    if not payload.name.strip():
        raise HTTPException(422, "Enter your name.")
    db.add(Message(room_id=room.id, author=payload.name, side="client", body=payload.body))
    record(db, db.get(Deal, db.get(Proposal, room.proposal_id).deal_id), "client", f"{payload.name} sent a question")
    db.commit()
    return messages_for(db, room)


@router.get("/rooms/{room_id}/messages", response_model=list[MessageOutput])
def internal_messages(room_id: int, user: User = Depends(current_user), db: Session = Depends(db_session)):
    return messages_for(db, room_for(db, user.workspace_id, room_id))


@router.post("/rooms/{room_id}/messages", status_code=201, response_model=list[MessageOutput])
def internal_message(
    room_id: int, payload: MessageInput, user: User = Depends(current_user), db: Session = Depends(db_session)
):
    room = room_for(db, user.workspace_id, room_id)
    db.add(Message(room_id=room.id, author=user.name, side="team", body=payload.body))
    db.commit()
    return messages_for(db, room)


def run_dict(run):
    return {
        k: getattr(run, k)
        for k in ("id", "deal_id", "proposal_id", "status", "section", "retry_of", "error", "events", "duration_ms")
    } | {"started_at": iso(run.started_at)}


@router.get("/workflows", response_model=list[WorkflowOutput])
def workflows(user: User = Depends(current_user), db: Session = Depends(db_session)):
    recover_stale_generations(db, user.workspace_id)
    return [
        run_dict(r)
        for r in db.scalars(
            select(WorkflowRun)
            .join(Deal)
            .where(Deal.workspace_id == user.workspace_id)
            .order_by(WorkflowRun.id.desc())
            .limit(100)
        ).all()
    ]


def enqueue(db, deal, payload, tasks, retry_of=None):
    recover_stale_generations(db)
    db.refresh(deal, with_for_update=True)
    if payload.proposal_id:
        proposal = owned_proposal(db, deal.workspace_id, payload.proposal_id)
        if proposal.deal_id != deal.id:
            raise HTTPException(422, "Proposal does not belong to this deal.")
        editable(proposal)
    if not payload.section and deal.value_cents <= 0:
        raise HTTPException(422, "Enter and save a positive deal value before generating a proposal.")
    if payload.section and not payload.proposal_id:
        raise HTTPException(422, "Select an existing proposal for section generation.")
    running = db.scalar(
        select(WorkflowRun).where(WorkflowRun.deal_id == deal.id, WorkflowRun.status.in_(["Queued", "Running"]))
    )
    if running:
        raise HTTPException(409, "A workflow is already active for this deal.")
    day = reserve_generation(db, db.get(Workspace, deal.workspace_id))
    run = WorkflowRun(
        deal_id=deal.id, proposal_id=payload.proposal_id, section=payload.section, retry_of=retry_of, quota_day=day
    )
    db.add(run)
    db.commit()
    tasks.add_task(run_workflow, run.id)
    return run_dict(run)


@router.post("/deals/{deal_id}/generate", status_code=202, response_model=WorkflowOutput)
def generate(
    deal_id: int,
    payload: GenerateInput,
    tasks: BackgroundTasks,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    return enqueue(db, owned_deal(db, user.workspace_id, deal_id), payload, tasks)


@router.post("/workflows/{run_id}/retry", status_code=202, response_model=WorkflowOutput)
def retry(run_id: int, tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(db_session)):
    run = db.scalar(
        select(WorkflowRun).join(Deal).where(WorkflowRun.id == run_id, Deal.workspace_id == user.workspace_id)
    )
    if not run or run.status != "Failed":
        raise HTTPException(409, "Only failed workflows can be retried.")
    return enqueue(
        db, db.get(Deal, run.deal_id), GenerateInput(proposal_id=run.proposal_id, section=run.section), tasks, run.id
    )


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(db_session)):
    deals = workspace_deals(db, user)
    proposals = workspace_proposals(db, user)
    stages = ["Discovery", "Qualified", "Proposal", "Negotiation", "Won", "Lost"]
    pipeline = [
        {
            "stage": s,
            "count": sum(d.stage == s for d in deals),
            "value_cents": sum(d.value_cents for d in deals if d.stage == s),
        }
        for s in stages
    ]
    open_deals = [d for d in deals if d.stage not in ("Won", "Lost")]
    activity = db.scalars(
        select(Activity).where(Activity.workspace_id == user.workspace_id).order_by(Activity.id.desc()).limit(12)
    ).all()
    runs = db.scalars(select(WorkflowRun).join(Deal).where(Deal.workspace_id == user.workspace_id)).all()
    decided = sum(d.stage in ("Won", "Lost") for d in deals)
    return {
        "generation": generation_usage(db, db.get(Workspace, user.workspace_id)),
        "pipeline": pipeline,
        "open_value_cents": sum(d.value_cents for d in open_deals),
        "won_value_cents": sum(d.value_cents for d in deals if d.stage == "Won"),
        "open_count": len(open_deals),
        "win_rate": round(100 * sum(d.stage == "Won" for d in deals) / decided) if decided else None,
        "proposal_count": len(proposals),
        "awaiting_approval": sum(p.status == "Draft" for p in proposals),
        "upcoming": [deal_dict(d) for d in sorted(open_deals, key=lambda d: d.due or "9999") if d.due][:5],
        "activity": [
            {"id": a.id, "deal_id": a.deal_id, "kind": a.kind, "detail": a.detail, "created_at": iso(a.created_at)}
            for a in activity
        ],
        "runs": {s: sum(r.status == s for r in runs) for s in ("Queued", "Running", "Completed", "Failed")},
        "as_of": date.today().isoformat(),
    }
