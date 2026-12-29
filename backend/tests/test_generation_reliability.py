import asyncio
import json
import time
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from dealforge import model_client, workflow
from dealforge.config import settings
from dealforge.database import SessionLocal
from dealforge.models import Deal, UsageBucket, WorkflowRun, Workspace, now
from dealforge.schemas import SECTION_KEYS
from dealforge.usage import recover_stale_generations, reserve_generation
from dealforge.model_client import ModelRequestError


def content():
    return {
        "title": "Commerce rollout",
        "sections": {key: "Deliver agreed analytics scope and review acceptance criteria." for key in SECTION_KEYS},
        "pricing": [
            {"name": "Dashboard delivery", "quantity": 1, "unit_cents": 80},
            {"name": "Finance reconciliation", "quantity": 1, "unit_cents": 20},
        ],
        "milestones": [{"name": "Delivery", "duration": "Agreed phase"}],
        "risks": [],
    }


def demo(client):
    response = client.post("/api/auth/demo")
    assert response.status_code == 201
    user = response.json()["user"]
    headers = {"Authorization": "Bearer " + response.json()["token"]}
    deal = next(
        d for d in client.get("/api/deals", headers=headers).json() if d["title"] == "Commerce analytics rollout"
    )
    return user, headers, deal


def test_transient_and_invalid_response_retry_on_same_click(client, monkeypatch):
    for _ in range(3):
        user, h, deal = demo(client)
        calls = []

        def provider(*args, timeout):
            calls.append(timeout)
            if len(calls) == 1:
                raise ModelRequestError("The proposal service is temporarily unavailable.")
            if len(calls) == 2:
                return {"sections": {"Terms": "Incomplete"}}
            return content()

        monkeypatch.setattr(workflow, "_sleep", lambda seconds: None)
        monkeypatch.setattr(workflow, "request_model", provider)
        start = time.monotonic()
        assert user["generation"]["remaining"] == 10
        assert client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={}).status_code == 202
        runs = client.get("/api/workflows", headers=h).json()
        assert len(runs) == 1 and runs[0]["status"] == "Completed", runs
        assert time.monotonic() - start < 30
        assert len(calls) == 3 and all(0 < t <= 13.0 for t in calls)
        assert sum(e["name"].startswith("Provider attempt") for e in runs[0]["events"]) == 2
        p = next(p for p in client.get("/api/proposals", headers=h).json() if p["id"] == runs[0]["proposal_id"])
        assert p["total_cents"] == deal["value_cents"]
        assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 9


def test_exhausted_attempts_refund_workspace_and_global_budget(client, monkeypatch):
    monkeypatch.setattr(settings(), "ai_global_daily_limit", 1)
    monkeypatch.setattr(settings(), "ai_global_monthly_limit", 1)
    user, h, deal = demo(client)
    calls = []

    def unavailable(*args, **kwargs):
        calls.append(True)
        raise ModelRequestError("The proposal service is temporarily unavailable.")

    monkeypatch.setattr(workflow, "_sleep", lambda seconds: None)
    monkeypatch.setattr(workflow, "request_model", unavailable)
    r = client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={})
    assert r.status_code == 202
    failed = client.get("/api/workflows", headers=h).json()[0]
    assert failed["status"] == "Failed" and len(calls) == 5
    assert failed["proposal_id"] is None
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 10
    with SessionLocal() as db:
        assert {
            b.count
            for b in db.scalars(
                select(UsageBucket).where(
                    UsageBucket.scope.in_(
                        ["ai:global:day", "ai:global:month", f"ai:workspace:{user['workspace']['id']}"]
                    )
                )
            )
        } == {0}
    monkeypatch.setattr(workflow, "request_model", lambda *args, **kwargs: content())
    assert client.post(f"/api/workflows/{failed['id']}/retry", headers=h).status_code == 202
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 9


def test_permanent_error_is_not_retried_and_refunds(client, monkeypatch):
    _, h, deal = demo(client)
    calls = []

    def permanent(*args, **kwargs):
        calls.append(True)
        raise ModelRequestError("Proposal generation could not be completed.", retryable=False)

    monkeypatch.setattr(workflow, "request_model", permanent)
    assert client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={}).status_code == 202
    assert len(calls) == 1
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 10


def test_stale_generation_releases_exactly_once(client):
    user, h, deal = demo(client)
    with SessionLocal() as db:
        workspace = db.get(Workspace, user["workspace"]["id"])
        day = reserve_generation(db, workspace)
        run = WorkflowRun(deal_id=deal["id"], status="Running", quota_day=day, started_at=now() - timedelta(minutes=3))
        db.add(run)
        db.commit()
        run_id = run.id
        recover_stale_generations(db, workspace.id)
        recover_stale_generations(db, workspace.id)
        db.refresh(run)
        assert run.status == "Failed" and run.quota_day is None
        assert db.get(Deal, deal["id"]).workspace_id == workspace.id
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 10
    workflow.run_workflow(run_id)
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 10


def test_provider_timeout_is_wall_clock_bounded(monkeypatch):
    monkeypatch.setattr(settings(), "llm_api_key", "test-only-unused-key")
    original_client = httpx.AsyncClient

    async def slow_response(_request):
        await asyncio.sleep(1)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content())}}]})

    monkeypatch.setattr(
        model_client.httpx,
        "AsyncClient",
        lambda **kw: original_client(transport=httpx.MockTransport(slow_response), **kw),
    )
    start = time.monotonic()
    with pytest.raises(ModelRequestError, match="deadline") as error:
        model_client.request_model("requirements", None, timeout=0.05)
    assert error.value.retryable and time.monotonic() - start < 0.5


def test_compact_gemini_payload_and_http_503(monkeypatch):
    monkeypatch.setattr(settings(), "llm_api_key", "test-only-unused-key")
    monkeypatch.setattr(settings(), "llm_model", "gemini-helium")
    monkeypatch.setattr(settings(), "llm_base_url", "https://generativelanguage.googleapis.com/v1beta/openai/")
    original_client = httpx.AsyncClient

    def response(request):
        payload = json.loads(request.content)
        assert payload["model"] == "gemini-helium" and payload["reasoning_effort"] == "minimal"
        assert payload["max_tokens"] <= 800
        return httpx.Response(503)

    monkeypatch.setattr(
        model_client.httpx, "AsyncClient", lambda **kw: original_client(transport=httpx.MockTransport(response), **kw)
    )
    with pytest.raises(ModelRequestError, match="temporarily unavailable") as error:
        model_client.request_model("requirements", None, timeout=1)
    assert error.value.retryable


def test_compact_response_is_expanded_and_validated():
    raw = {
        "s": ["Agreed client scope."] * 5,
        "p": [["Dashboard delivery", 50], ["Finance reconciliation", 30], ["Handover", 20]],
        "m": [
            ["Discovery", "Initial phase", "Confirm scope"],
            ["Delivery", "Agreed phase", "Deliver scope"],
            ["Handover", "Final phase", "Review requirements"],
        ],
        "r": ["Confirm dependencies"],
    }
    result = model_client.expand_response(raw, None)
    assert set(result["sections"]) == set(SECTION_KEYS)
    assert len(result["pricing"]) == len(result["milestones"]) == 3
    assert result["pricing"][0]["unit_cents"] == 50
    with pytest.raises(ValueError):
        model_client.expand_response({**raw, "p": [["", -1]]}, None)
    assert model_client.expand_response({"s": ["Updated terms."]}, "Terms")["sections"] == {"Terms": "Updated terms."}


def test_timeout_leaves_meaningful_retry_budget(client, monkeypatch):
    _, h, deal = demo(client)
    calls = []

    # Advance the workflow's deadline clock without waiting for a real network timeout.
    real_monotonic = time.monotonic
    offset = 0.0

    def clock():
        return real_monotonic() + offset

    monkeypatch.setattr(workflow.time, "monotonic", clock)

    def provider(*args, timeout):
        nonlocal offset
        calls.append(timeout)
        if len(calls) == 1:
            offset += timeout
            raise ModelRequestError("Proposal service did not respond within the attempt deadline.")
        assert timeout >= 12.0
        return content()

    monkeypatch.setattr(workflow, "_sleep", lambda seconds: None)
    monkeypatch.setattr(workflow, "request_model", provider)
    assert client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={}).status_code == 202
    run = client.get("/api/workflows", headers=h).json()[0]
    assert run["status"] == "Completed" and len(calls) == 2
    assert client.get("/api/me", headers=h).json()["generation"]["remaining"] == 9


def test_http_429_is_retryable_with_human_message(monkeypatch):
    monkeypatch.setattr(settings(), "llm_api_key", "test-only-unused-key")
    original_client = httpx.AsyncClient
    monkeypatch.setattr(
        model_client.httpx,
        "AsyncClient",
        lambda **kw: original_client(
            transport=httpx.MockTransport(lambda request: httpx.Response(429, headers={"retry-after": "2"})), **kw
        ),
    )
    with pytest.raises(ModelRequestError, match="busy right now") as error:
        model_client.request_model("requirements", None, timeout=1)
    assert error.value.retryable and error.value.retry_after == 2.0
    assert "429" not in str(error.value)
    assert [workflow._backoff_seconds(a, None) for a in (1, 2, 3, 4)] == [2.0, 4.0, 8.0, 15.0]
    assert workflow._backoff_seconds(1, 30.0) == 30.0
    assert workflow.MAX_ATTEMPTS == 5 and workflow.WORKFLOW_BUDGET_SECONDS == 90.0
