from dealforge.schemas import SECTION_KEYS
from dealforge import workflow


def create_deal(client, headers):
    response = client.post(
        "/api/deals",
        headers=headers,
        json={
            "title": "Inventory rollout",
            "client": "Hartwell",
            "requirements": "Build an inventory dashboard; confirm timeline and budget.",
            "value_cents": 500000,
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def proposal_content():
    return {
        "title": "Inventory rollout",
        "sections": {key: "Reviewed text for " + key for key in SECTION_KEYS},
        "pricing": [{"name": "Implementation", "quantity": 2, "unit_cents": 120000}],
        "milestones": [{"name": "Delivery", "duration": "Week 4", "description": "Acceptance testing"}],
    }


def test_login_and_isolation(client, auth):
    assert client.get("/api/deals").status_code == 401
    a, b = auth(), auth("bob")
    deal_id = create_deal(client, a)
    assert client.get("/api/deals", headers=b).json() == []
    assert client.get(f"/api/deals/{deal_id}/documents", headers=b).status_code == 404
    assert client.post("/api/auth/login", json={"email": "alice@example.test", "password": "wrong"}).status_code == 401


def test_full_manual_lifecycle(client, auth):
    a = auth()
    deal_id = create_deal(client, a)
    path = f"/api/deals/{deal_id}/documents"
    doc = client.post(path, headers=a, files={"file": ("requirements.txt", b"Approved scope", "text/plain")})
    assert doc.status_code == 201
    doc_id = doc.json()["id"]
    assert client.patch(f"/api/documents/{doc_id}/share?shared=true", headers=a).status_code == 200
    p = client.post("/api/proposals", headers=a, json={"deal_id": deal_id}).json()
    p_id = p["id"]
    url = f"/api/proposals/{p_id}"
    assert client.post(url + "/approve", headers=a).status_code == 422
    content = proposal_content() | {"version": p["version"]}
    saved = client.put(url, headers=a, json=content)
    assert saved.status_code == 200
    assert saved.json()["total_cents"] == 240000
    assert client.put(url, headers=a, json=content).status_code == 409
    assert len(client.get(url + "/versions", headers=a).json()) == 2
    assert client.post(url + "/approve", headers=a).status_code == 200
    room = client.post(url + "/publish", headers=a).json()
    public = "/api/public/" + room["token"]
    assert client.get(public).json()["snapshot"]["total_cents"] == 240000
    assert client.get(public + f"/documents/{doc_id}").content == b"Approved scope"
    assert client.post(public + "/messages", json={"name": "Client", "body": "Can we start Monday?"}).status_code == 201
    assert (
        client.post(f"/api/rooms/{room['id']}/messages", headers=a, json={"body": "Yes, pending approval."}).status_code
        == 201
    )
    assert len(client.get(public).json()["messages"]) == 2
    assert client.post(public + "/decision", json={"name": "Client", "decision": "Accepted"}).status_code == 200
    assert client.post(public + "/decision", json={"name": "Client", "decision": "Rejected"}).status_code == 409
    assert client.get("/api/deals", headers=a).json()[0]["stage"] == "Won"
    assert client.get("/api/overview", headers=a).json()["won_value_cents"] == 240000


def test_generation_failure_and_retry(client, auth):
    a = auth()
    deal_id = create_deal(client, a)
    assert client.post(f"/api/deals/{deal_id}/generate", headers=a, json={}).status_code == 202
    run = client.get("/api/workflows", headers=a).json()[0]
    assert run["status"] == "Failed"
    assert "not configured" in run["error"]
    assert run["events"][0]["status"] == "Completed"
    assert run["duration_ms"] >= 0
    assert client.post(f"/api/workflows/{run['id']}/retry", headers=a).status_code == 202
    assert client.get("/api/workflows", headers=a).json()[0]["retry_of"] == run["id"]


def test_generation_with_test_provider(client, auth, monkeypatch):
    a = auth()
    deal_id = create_deal(client, a)
    # Explicit test double for a model provider; never used in the application.
    monkeypatch.setattr(
        workflow, "request_model", lambda evidence, section, **kwargs: proposal_content() | {"risks": ["Confirm scope"]}
    )
    assert client.post(f"/api/deals/{deal_id}/generate", headers=a, json={}).status_code == 202
    run = client.get("/api/workflows", headers=a).json()[0]
    assert run["status"] == "Completed", run
    assert len(run["events"]) == 4
    p = client.get("/api/proposals", headers=a).json()[0]
    assert p["risks"] == ["Confirm scope"]
    assert p["total_cents"] == 500000
    assert len(p["pricing"]) == 3
    monkeypatch.setattr(
        workflow,
        "request_model",
        lambda evidence, section, **kwargs: proposal_content() | {"sections": {key: "Updated" for key in SECTION_KEYS}},
    )
    assert (
        client.post(
            f"/api/deals/{deal_id}/generate", headers=a, json={"proposal_id": p["id"], "section": "Approach"}
        ).status_code
        == 202
    )
    p2 = client.get("/api/proposals", headers=a).json()[0]
    assert p2["sections"]["Approach"] == "Updated"
    assert p2["sections"]["Terms"] == p["sections"]["Terms"]
    assert p2["pricing"] == p["pricing"]


def test_review_validation(client, auth):
    a = auth()
    d = create_deal(client, a)
    assert (
        client.post(
            f"/api/deals/{d}/documents", headers=a, files={"file": ("image.png", b"not png", "image/png")}
        ).status_code
        == 415
    )
    p = client.post("/api/proposals", headers=a, json={"deal_id": d}).json()
    content = proposal_content() | {"version": p["version"]}
    content["pricing"][0]["unit_cents"] = -1
    assert client.put(f"/api/proposals/{p['id']}", headers=a, json=content).status_code == 422


def test_request_changes_and_republish(client, auth):
    headers = auth()
    deal_id = create_deal(client, headers)
    proposal = client.post("/api/proposals", headers=headers, json={"deal_id": deal_id}).json()
    path = f"/api/proposals/{proposal['id']}"
    updated = client.put(path, headers=headers, json=proposal_content() | {"version": proposal["version"]}).json()
    assert client.post(path + "/approve", headers=headers).status_code == 200
    room = client.post(path + "/publish", headers=headers).json()
    public_path = "/api/public/" + room["token"]
    assert (
        client.post(
            public_path + "/decision",
            json={"name": "Client", "decision": "Changes requested", "note": "Revisit timeline"},
        ).status_code
        == 200
    )
    changed = proposal_content()
    changed["sections"]["Scope of work"] = "Revised scope"
    updated = client.put(path, headers=headers, json=changed | {"version": updated["version"]})
    assert updated.status_code == 200
    assert client.get(public_path).json()["snapshot"]["sections"]["Scope of work"] != "Revised scope"
    assert client.post(path + "/approve", headers=headers).status_code == 200
    room2 = client.post(path + "/publish", headers=headers).json()
    assert room2["token"] == room["token"]
    assert client.get(public_path).json()["snapshot"]["sections"]["Scope of work"] == "Revised scope"
    assert client.post(public_path + "/decision", json={"name": "Client", "decision": "Rejected"}).status_code == 200
    assert client.get("/api/deals", headers=headers).json()[0]["stage"] == "Lost"
