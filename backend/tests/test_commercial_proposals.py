import pytest

from dealforge import workflow
from dealforge.proposal_drafting import allocate_pricing, contains_meta
from dealforge.schemas import SECTION_KEYS
from dealforge.services import total


@pytest.mark.parametrize("budget", [1, 2, 3, 99999, 7800003, 1_000_000_000])
def test_price_allocation_reconciles_every_cent(budget):
    raw = [
        {"name": "Discovery", "quantity": 1, "unit_cents": 4200},
        {"name": "Implementation", "quantity": 2, "unit_cents": 9700},
        {"name": "Handover", "quantity": 1, "unit_cents": 1000},
    ]
    for source in ([], raw, [{"name": "Test proposal", "unit_cents": 0}], None):
        items = allocate_pricing(source, budget)
        assert total(items) == budget
        assert all(item["quantity"] == 1 and item["unit_cents"] > 0 for item in items)


def test_full_generation_has_client_ready_pricing_and_terms(client, auth, monkeypatch):
    h = auth()
    deal = client.post(
        "/api/deals",
        headers=h,
        json={
            "title": "Warehouse visibility",
            "client": "Atlas Freight",
            "requirements": "Build inventory alerts and warehouse reporting.",
            "value_cents": 4850099,
        },
    ).json()

    def model(evidence, section, **kwargs):
        assert "4850099 minor units (USD)" in evidence
        return {
            "title": "Warehouse visibility",
            "sections": {
                key: "Deliver warehouse reporting against agreed acceptance criteria. This is a test proposal."
                for key in SECTION_KEYS
            }
            | {
                "Terms": "This is a test proposal. AI-generated content. For testing purposes.",
                "Deliverables": "Configure stock alerts and complete acceptance testing.",
            },
            "pricing": [
                {"name": "Inventory dashboard", "quantity": 1, "unit_cents": 300},
                {"name": "Stock alert integration", "quantity": 1, "unit_cents": 200},
            ],
            "milestones": [],
            "risks": ["Confirm API access."],
        }

    monkeypatch.setattr(workflow, "request_model", model)
    run = client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={})
    assert run.status_code == 202
    latest = client.get("/api/workflows", headers=h).json()[0]
    assert latest["status"] == "Completed", latest
    proposal = client.get("/api/proposals", headers=h).json()[0]
    assert proposal["total_cents"] == deal["value_cents"] == total(proposal["pricing"])
    assert [p["name"] for p in proposal["pricing"]] == ["Inventory dashboard", "Stock alert integration"]
    assert all(not contains_meta(s) for s in proposal["sections"].values())
    assert "acceptance testing" in proposal["sections"]["Deliverables"]
    assert "payment milestones" in proposal["sections"]["Terms"]
    assert proposal["milestones"]
    assert client.post(f"/api/proposals/{proposal['id']}/approve", headers=h).status_code == 200
    room = client.post(f"/api/proposals/{proposal['id']}/publish", headers=h).json()
    snapshot = client.get("/api/public/" + room["token"]).json()["snapshot"]
    assert snapshot["total_cents"] == deal["value_cents"]
    assert not contains_meta(snapshot["sections"]["Terms"])


def test_zero_budget_does_not_consume_generation(client, auth):
    h = auth()
    deal = client.post(
        "/api/deals",
        headers=h,
        json={"title": "New opportunity", "client": "Atlas Freight", "requirements": "Prepare scope."},
    ).json()
    before = client.get("/api/me", headers=h).json()["generation"]
    r = client.post(f"/api/deals/{deal['id']}/generate", headers=h, json={})
    assert r.status_code == 422
    assert client.get("/api/me", headers=h).json()["generation"] == before
    assert client.get("/api/workflows", headers=h).json() == []


def test_zero_quote_cannot_be_approved(client, auth):
    h = auth()
    deal = client.post(
        "/api/deals", headers=h, json={"title": "New opportunity", "client": "Atlas Freight", "value_cents": 2000}
    ).json()
    proposal = client.post("/api/proposals", headers=h, json={"deal_id": deal["id"]}).json()
    payload = {
        "title": proposal["title"],
        "version": proposal["version"],
        "sections": {key: "Agreed project scope." for key in SECTION_KEYS},
        "pricing": [{"name": "Work package", "quantity": 1, "unit_cents": 0}],
        "milestones": [{"name": "Delivery", "duration": "Final phase"}],
    }
    path = f"/api/proposals/{proposal['id']}"
    assert client.put(path, headers=h, json=payload).status_code == 200
    assert client.post(path + "/approve", headers=h).status_code == 422
