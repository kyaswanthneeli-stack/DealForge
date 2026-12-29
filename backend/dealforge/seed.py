import argparse
from datetime import date, timedelta

from sqlalchemy import select

from .auth import hash_password
from .config import settings
from .database import SessionLocal
from .models import User, Workspace, Deal, Proposal, Room
from .services import add_version, record, snapshot
import secrets


def seed_demo():
    if not settings().demo_seed:
        raise RuntimeError("Set DEMO_SEED=true to load the demonstration workspace.")
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "demo@dealforge.local")):
            return
        workspace = Workspace(name="Northline Studio", currency="USD")
        db.add(workspace)
        db.flush()
        db.add(
            User(
                workspace_id=workspace.id,
                email="demo@dealforge.local",
                name="Alex Morgan",
                password_hash=hash_password("DealForgeDemo!2026"),
            )
        )
        data = [
            ("Customer portal redesign", "Meridian Financial", "Sarah Chen", "Negotiation", 48500, 5),
            ("Inventory operations platform", "Hartwell Logistics", "Omar Patel", "Proposal", 72000, 8),
            ("Commerce analytics rollout", "Aster Commerce", "Leah Wilson", "Qualified", 36000, 12),
            ("Partner onboarding system", "Oakridge Partners", "James Park", "Discovery", 28000, 16),
            ("Support knowledge platform", "Kestrel Health", "Maya Brooks", "Won", 54000, -5),
            ("Vendor compliance dashboard", "Cedar Manufacturing", "Daniel Reed", "Lost", 19000, -8),
            ("Service desk modernization", "Bramble Energy", "Nina Shah", "Proposal", 32000, 3),
        ]
        for i, (title, client, contact, stage, amount, days) in enumerate(data):
            brief = {
                0: "Redesign the authenticated banking customer portal. Improve account navigation, accessibility and responsive self-service. Deliver research, design system, tested frontend, and handover.",
                1: "Build a warehouse inventory dashboard with purchase order reconciliation, stock alerts and CSV exports. Integrate with the existing ERP using approved API access.",
                4: "Create a searchable knowledge base with role-based access, editorial workflow and support article migration.",
                6: "Consolidate support requests into a unified service desk with queue routing and operational reporting.",
            }.get(i, f"Discovery and delivery planning for {title.lower()}. Confirm scope with {contact}.")
            d = Deal(
                workspace_id=workspace.id,
                title=title,
                client=client,
                contact=contact,
                stage=stage,
                value_cents=amount * 100,
                requirements=brief,
                due=(date.today() + timedelta(days=days)).isoformat(),
            )
            db.add(d)
            db.flush()
            if i in (0, 1, 4, 6):
                status = {0: "Published", 1: "Draft", 4: "Accepted", 6: "Approved"}[i]
                sections = {
                    "Executive summary": f"Northline Studio proposes a focused delivery engagement with {client} to implement the {title.lower()}. The work will establish a validated implementation plan, deliver the agreed solution and support operational handover.",
                    "Scope of work": brief,
                    "Deliverables": "• Validated requirements and delivery plan\n• Working implementation and acceptance tests\n• Operational documentation and handover workshop",
                    "Approach": "We will begin with a requirements workshop, validate the design with stakeholders, implement in short review cycles and complete acceptance testing before release.",
                    "Terms": "Payment is due against agreed milestones. Changes to the reviewed scope require written approval. Client access and stakeholder availability are delivery dependencies.",
                }
                p = Proposal(
                    deal_id=d.id,
                    title=title,
                    status=status,
                    sections=sections,
                    pricing=[
                        {"name": "Discovery and design", "quantity": 1, "unit_cents": amount * 20},
                        {"name": "Implementation and testing", "quantity": 1, "unit_cents": amount * 65},
                        {"name": "Handover and documentation", "quantity": 1, "unit_cents": amount * 15},
                    ],
                    milestones=[
                        {
                            "name": "Discovery and approval",
                            "duration": "Weeks 1–2",
                            "description": "Confirm requirements and success criteria.",
                        },
                        {
                            "name": "Implementation",
                            "duration": "Weeks 3–6",
                            "description": "Build, review and test the agreed scope.",
                        },
                        {
                            "name": "Acceptance and handover",
                            "duration": "Week 7",
                            "description": "Complete acceptance tests and documentation.",
                        },
                    ],
                    risks=["Confirm client system access before implementation."],
                )
                db.add(p)
                db.flush()
                add_version(db, p)
                if status in ("Published", "Accepted"):
                    db.add(
                        Room(
                            proposal_id=p.id,
                            token=secrets.token_urlsafe(32),
                            status=status,
                            snapshot=snapshot(p, d, workspace, []),
                        )
                    )
                record(db, d, "demo", f"Demo proposal · {status.lower()}")
        db.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--email")
    parser.add_argument("--name")
    parser.add_argument("--workspace")
    args = parser.parse_args()
    if args.demo:
        seed_demo()
        return
    if not all((args.email, args.name, args.workspace)):
        parser.error("Provide --email, --name, --workspace or --demo.")
    from getpass import getpass

    password = getpass("Password (12 characters minimum): ")
    if len(password) < 12:
        parser.error("Password must have at least 12 characters.")
    with SessionLocal() as db:
        w = Workspace(name=args.workspace)
        db.add(w)
        db.flush()
        db.add(User(workspace_id=w.id, email=args.email.lower(), name=args.name, password_hash=hash_password(password)))
        db.commit()


if __name__ == "__main__":
    main()
