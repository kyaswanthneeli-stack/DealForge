import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Stage = Literal["Discovery", "Qualified", "Proposal", "Negotiation", "Won", "Lost"]
SECTION_KEYS = ("Executive summary", "Scope of work", "Deliverables", "Approach", "Terms")


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class Register(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=2, max_length=120)
    workspace: str = Field(min_length=2, max_length=120)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if not isinstance(value, str):
            raise ValueError("Enter a valid email address.")
        email = value.strip().lower()
        local, sep, domain = email.rpartition("@")
        if (
            not sep
            or len(local) > 64
            or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+", local)
            or local.startswith(".")
            or local.endswith(".")
            or ".." in local
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain)
            or domain == "dealforge.invalid"
            or domain.endswith(".dealforge.invalid")
        ):
            raise ValueError("Enter a valid email address.")
        return email

    @field_validator("name", "workspace", mode="before")
    @classmethod
    def clean_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class GenerationUsage(BaseModel):
    daily_limit: int = Field(ge=0)
    remaining: int = Field(ge=0)


class WorkspaceInfo(BaseModel):
    id: int
    name: str
    currency: str


class UserInfo(BaseModel):
    name: str
    email: str
    workspace: WorkspaceInfo
    model_configured: bool
    model: str
    demo: bool
    demo_expires_at: str | None
    generation: GenerationUsage


class AuthResponse(BaseModel):
    token: str
    user: UserInfo


class DealInput(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    client: str = Field(min_length=2, max_length=120)
    contact: str = Field(default="", max_length=120)
    requirements: str = Field(default="", max_length=40000)
    value_cents: int = Field(default=0, ge=0, le=1_000_000_000)
    stage: Stage = "Discovery"
    due: str = ""

    @field_validator("due")
    @classmethod
    def validate_due(cls, value):
        if value:
            from datetime import date

            date.fromisoformat(value)
        return value


class PriceItem(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    quantity: int = Field(ge=1, le=10000)
    unit_cents: int = Field(ge=0, le=100_000_000)


class Milestone(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    duration: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)


class ProposalContent(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    sections: dict[str, str]
    pricing: list[PriceItem] = Field(default_factory=list, max_length=50)
    milestones: list[Milestone] = Field(default_factory=list, max_length=30)

    @field_validator("sections")
    @classmethod
    def validate_sections(cls, value):
        if set(value) != set(SECTION_KEYS) or any(len(v) > 20000 for v in value.values()):
            raise ValueError("Use the five supported document sections, each under 20,000 characters.")
        return value

    @field_validator("pricing")
    @classmethod
    def validate_total(cls, prices):
        if sum(p.quantity * p.unit_cents for p in prices) > 1_000_000_000:
            raise ValueError("Total exceeds the supported limit.")
        return prices


class ProposalUpdate(ProposalContent):
    version: int = Field(ge=1)


class GenerateInput(BaseModel):
    proposal_id: int | None = None
    section: str | None = None

    @field_validator("section")
    @classmethod
    def valid_section(cls, v):
        if v is not None and v not in SECTION_KEYS:
            raise ValueError("Unknown section")
        return v


class Decision(BaseModel):
    decision: Literal["Accepted", "Rejected", "Changes requested"]
    name: str = Field(min_length=2, max_length=120)
    note: str = Field(default="", max_length=4000)


class MessageInput(BaseModel):
    name: str = Field(default="", max_length=120)
    body: str = Field(min_length=1, max_length=4000)


class WorkspaceUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class ProposalCreate(BaseModel):
    deal_id: int


class DealOutput(DealInput):
    id: int
    updated_at: str


class ProposalOutput(ProposalContent):
    id: int
    deal_id: int
    status: str
    risks: list[str]
    version: int
    total_cents: int
    updated_at: str


class DocumentOutput(BaseModel):
    id: int
    name: str
    characters: int
    share_with_client: bool
    created_at: str


class WorkflowStep(BaseModel):
    name: str
    status: Literal["Completed", "Failed"]
    duration_ms: int
    summary: str


class WorkflowOutput(BaseModel):
    id: int
    deal_id: int
    proposal_id: int | None
    status: Literal["Queued", "Running", "Completed", "Failed"]
    section: str | None
    retry_of: int | None
    error: str
    events: list[WorkflowStep]
    duration_ms: int | None
    started_at: str


class DocumentReference(BaseModel):
    id: int
    name: str


class SnapshotOutput(ProposalContent):
    id: int
    deal_id: int
    status: str
    version: int
    total_cents: int
    updated_at: str
    client: str
    company: str
    currency: str
    documents: list[DocumentReference]


class RoomOutput(BaseModel):
    id: int
    proposal_id: int
    token: str
    status: str
    created_at: str
    decided_at: str | None
    snapshot: SnapshotOutput


class MessageOutput(BaseModel):
    id: int
    author: str
    side: Literal["client", "team"]
    body: str
    created_at: str


class PublicRoomOutput(BaseModel):
    status: str
    snapshot: SnapshotOutput
    messages: list[MessageOutput]
    decided_at: str | None
