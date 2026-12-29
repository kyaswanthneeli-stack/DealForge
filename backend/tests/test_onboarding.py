from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from dealforge import workflow
from dealforge.config import settings
from dealforge.database import SessionLocal
from dealforge.models import User, Workspace, now
from dealforge.schemas import SECTION_KEYS
from dealforge.usage import consume


def register(client, email="new@example.com", **changes):
    return client.post(
        "/api/auth/register",
        json={
            "name": "Alex Smith",
            "workspace": "Harbor Studio",
            "email": email,
            "password": "a-long-private-password",
            **changes,
        },
    )


def headers(response):
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_registration_creates_private_workspace(client, auth):
    response = register(client, " New@Example.com ")
    assert response.status_code == 201, response.json()
    user = response.json()["user"]
    assert user["email"] == "new@example.com"
    assert user["workspace"]["name"] == "Harbor Studio"
    assert user["demo"] is False
    assert client.get("/api/deals", headers=headers(response)).json() == []
    assert client.get("/api/me", headers=headers(response)).json()["workspace"]["id"] == user["workspace"]["id"]
    assert user["workspace"]["id"] != client.get("/api/me", headers=auth()).json()["workspace"]["id"]
    with SessionLocal() as db:
        stored = db.scalar(select(User).where(User.email == "new@example.com"))
        assert stored.password_hash != "a-long-private-password"
    assert register(client, "NEW@example.com").status_code == 409
    assert (
        client.post(
            "/api/auth/login", json={"email": "NEW@example.com", "password": "a-long-private-password"}
        ).status_code
        == 200
    )


def test_registration_validation_and_switch(client, monkeypatch):
    response = register(client, password="short")
    assert response.status_code == 422
    assert all("input" not in error for error in response.json()["detail"])
    assert register(client, email="invalid").status_code == 422
    assert register(client, workspace="   ").status_code == 422
    assert register(client, email="visitor@demo.dealforge.invalid").status_code == 422
    monkeypatch.setattr(settings(), "public_registration", False)
    assert register(client).status_code == 403


def test_demo_session_has_isolated_real_sample_records(client, auth):
    a, b = client.post("/api/auth/demo"), client.post("/api/auth/demo")
    assert a.status_code == b.status_code == 201
    ua, ub = a.json()["user"], b.json()["user"]
    assert ua["demo"] and ua["demo_expires_at"]
    assert ua["generation"] == {"daily_limit": 10, "remaining": 10}
    assert "model" not in ua and "model_configured" not in ua
    assert ua["workspace"]["id"] != ub["workspace"]["id"]
    da = client.get("/api/deals", headers=headers(a)).json()
    db = client.get("/api/deals", headers=headers(b)).json()
    assert len(da) == len(db) == 7
    assert {d["id"] for d in da}.isdisjoint({d["id"] for d in db})
    assert client.get(f"/api/deals/{da[0]['id']}/documents", headers=headers(b)).status_code == 404
    assert client.get("/api/deals", headers=auth()).json() == []
    assert client.get("/api/workflows", headers=headers(a)).json() == []
    assert client.get("/api/proposals", headers=headers(a)).json()
    rooms = client.get("/api/rooms", headers=headers(a)).json()
    assert rooms
    with SessionLocal() as session:
        workspace = session.get(Workspace, ua["workspace"]["id"])
        workspace.demo_expires_at = now() - timedelta(minutes=1)
        session.commit()
    assert client.get("/api/me", headers=headers(a)).status_code == 401
    assert client.get("/api/public/" + rooms[0]["token"]).status_code == 404
    assert client.get("/api/me", headers=headers(b)).status_code == 200


def test_ai_limits_apply_to_generation_and_retries(client, auth, monkeypatch):
    monkeypatch.setattr(settings(), "ai_workspace_daily_limit", 1)
    monkeypatch.setattr(settings(), "ai_global_daily_limit", 2)
    monkeypatch.setattr(settings(), "ai_global_monthly_limit", 2)
    monkeypatch.setattr(
        workflow,
        "request_model",
        lambda *_, **kwargs: {
            "title": "Test proposal",
            "sections": {key: "Reviewed text" for key in SECTION_KEYS},
            "pricing": [],
            "milestones": [],
            "risks": [],
        },
    )
    a, b = auth(), auth("bob")

    def deal(h):
        r = client.post(
            "/api/deals",
            headers=h,
            json={
                "title": "Test deal",
                "client": "Test client",
                "requirements": "Prepare documented scope.",
                "value_cents": 100000,
            },
        )
        assert r.status_code == 201
        return r.json()["id"]

    def generate(h, d):
        return client.post(f"/api/deals/{d}/generate", headers=h, json={})

    da, db = deal(a), deal(b)
    assert generate(a, da).status_code == 202
    assert generate(a, da).status_code == 429
    assert client.get("/api/me", headers=a).json()["generation"]["remaining"] == 0
    assert generate(b, db).status_code == 202
    # A third workspace cannot bypass the shared global monthly budget.
    c = headers(register(client))
    assert generate(c, deal(c)).status_code == 429
    assert len(client.get("/api/workflows", headers=a).json()) == 1


def test_failed_retry_releases_quota(client, auth, monkeypatch):
    monkeypatch.setattr(settings(), "ai_workspace_daily_limit", 2)
    a = auth()
    d = client.post(
        "/api/deals",
        headers=a,
        json={"title": "Test deal", "client": "Test client", "requirements": "Scope.", "value_cents": 100000},
    ).json()
    path = f"/api/deals/{d['id']}/generate"
    r = client.post(path, headers=a, json={})
    assert r.status_code == 202
    retry = client.post(f"/api/workflows/{r.json()['id']}/retry", headers=a)
    assert retry.status_code == 202
    assert client.post(f"/api/workflows/{retry.json()['id']}/retry", headers=a).status_code == 202
    assert client.get("/api/me", headers=a).json()["generation"]["remaining"] == 2


def test_atomic_counter_cannot_exceed_limit(client):
    def attempt(_):
        with SessionLocal() as db:
            try:
                consume(db, "test:race", "2026-12-29", 2, "Limited")
                db.commit()
                return True
            except HTTPException as exc:
                assert exc.status_code == 429
                return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(attempt, range(6))) == 2
