import runpy
from pathlib import Path

from fastapi.routing import APIRoute

from backend.db import DATA, connect
from backend.main import app


def test_queue(client):
    claims = client.get("/api/claims").json()
    assert [claim["claim_id"] for claim in claims] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert {claim["state"] for claim in claims} == {"waiting"}
    assert {claim["decision"] for claim in claims} == {None}


def test_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert claim["customer_name"] == "Maya Patel"
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420
    assert claim["decision"] is None


def test_unknown_ids(client):
    for path in (
        "/api/claims/CLM-9999",
        "/api/claims/CLM-9999/steps",
        "/api/policies/POL-9999",
        "/api/customers/CUS-9999/claims",
    ):
        assert client.get(path).status_code == 404


def test_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["trip"]["destination"] == "Rome, Italy"


def test_claim_history_has_no_contact_details(client):
    history = client.get("/api/customers/CUS-3001/claims").json()
    assert [claim["claim_id"] for claim in history] == ["CLM-0412"]
    assert set(history[0]) == {
        "claim_id",
        "filed_on",
        "incident_date",
        "claim_type",
        "summary",
        "outcome",
        "amount_paid",
    }


def test_handlers(client):
    names = [handler["name"] for handler in client.get("/api/handlers").json()]
    assert names == ["Dana Whitfield", "Marcus Oyelaran", "Priya Raman"]


def test_instructions_include_the_policy_wording(client):
    text = client.get("/api/instructions").json()["text"]
    assert text.startswith("You are the UnderCover Agent.")
    assert (DATA / "policy_wording.md").read_text(encoding="utf-8") in text


def test_only_the_named_files_are_read(client, monkeypatch):
    opened = []
    read_text = Path.read_text

    def record(path, *args, **kwargs):
        opened.append(path.relative_to(DATA.parent).as_posix())
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", record)
    runpy.run_module("backend.seed", run_name="__main__")
    client.get("/api/instructions")
    assert sorted(opened) == [
        "backend/instructions.md",
        "data/claims.json",
        "data/company.json",
        "data/customers.json",
        "data/handlers.json",
        "data/policies.json",
        "data/policy_wording.md",
    ]


def test_seed_resets_the_queue(client):
    with connect() as db:
        db.execute("UPDATE claims SET started_at = 'now', thread_id = 'thread-1'")
    assert client.get("/api/claims/CLM-1001").json()["state"] == "in_progress"
    runpy.run_module("backend.seed", run_name="__main__")
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert {claim["state"] for claim in claims} == {"waiting"}


def test_every_operation_follows_the_standard():
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    schema = app.openapi()
    assert {route.operation_id for route in routes} == {
        "health",
        "list_claims",
        "get_claim",
        "list_steps",
        "get_policy",
        "get_claim_history",
        "list_handlers",
        "get_instructions",
        "start_claim",
        "record_step",
        "decide_claim",
        "pay_claim",
        "sign_off_claim",
    }
    for route in routes:
        assert route.operation_id == route.name
        assert route.description
        assert "\n" not in route.description
        assert not route.dependant.query_params
    for name, model in schema["components"]["schemas"].items():
        if name.endswith("Request"):
            assert set(model["required"]) == set(model["properties"])
