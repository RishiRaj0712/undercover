import pytest

CLAIM = "/api/claims/CLM-1001"


def start(client):
    return client.post(f"{CLAIM}/start", json={"thread_id": "thread-1"})


def decide(client, decision="approve", payout=420.0):
    body = {
        "decision": decision,
        "payout": payout,
        "reason": "The delay passed the waiting period.",
        "policy_section": "3. Trip Delay",
    }
    return client.post(f"{CLAIM}/decision", json=body)


def pay(client, amount):
    return client.post(f"{CLAIM}/payment", json={"amount": amount})


def sign_off(client, handler_id="HND-01"):
    return client.post(f"{CLAIM}/sign-off", json={"handler_id": handler_id})


def record(client, name):
    step = {"kind": "tool_call", "name": name, "content": "{}"}
    return client.post(f"{CLAIM}/steps", json=step)


def claim(client):
    return client.get(CLAIM).json()


def test_an_approval_is_paid(client):
    assert claim(client)["state"] == "waiting"
    assert start(client).json()["state"] == "in_progress"
    assert record(client, "get_claim").status_code == 200
    assert record(client, "get_policy").status_code == 200
    assert claim(client)["state"] == "in_progress"
    assert decide(client).status_code == 200
    assert claim(client)["state"] == "decided"
    assert claim(client)["payment"] is None
    assert pay(client, 420).json()["amount"] == 420
    assert claim(client)["state"] == "decided"
    assert claim(client)["payment"]["amount"] == 420
    assert claim(client)["decision"]["policy_section"] == "3. Trip Delay"
    assert client.get("/api/claims").json()[0]["decision"] == "approve"
    steps = client.get(f"{CLAIM}/steps").json()
    assert [(step["name"], step["thread_id"]) for step in steps] == [
        ("get_claim", "thread-1"),
        ("get_policy", "thread-1"),
    ]


def test_the_limit_itself_needs_no_sign_off(client):
    start(client)
    decide(client, payout=1000.00)
    assert claim(client)["state"] == "decided"
    assert pay(client, 1000.00).status_code == 200


def test_over_the_limit_waits_for_sign_off(client):
    start(client)
    decide(client, payout=1000.01)
    blocked = pay(client, 1000.01)
    assert blocked.status_code == 409
    assert "sign-off" in blocked.json()["detail"]
    assert claim(client)["payment"] is None
    assert claim(client)["state"] == "waiting_for_sign_off"

    signed = sign_off(client).json()
    assert signed["state"] == "decided"
    assert signed["sign_off"]["handler_name"] == "Dana Whitfield"
    assert signed["sign_off"]["signed_off_at"]
    assert signed["payment"]["amount"] == 1000.01
    assert pay(client, 1000.01).status_code == 409
    assert sign_off(client).status_code == 409


def test_payment_must_match_and_happens_once(client):
    assert pay(client, 420).status_code == 409
    start(client)
    assert pay(client, 420).status_code == 409
    decide(client)
    assert pay(client, 419.99).status_code == 409
    assert pay(client, 420).status_code == 200
    assert pay(client, 420).status_code == 409


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_only_approvals_are_paid(client, decision):
    start(client)
    assert decide(client, decision, 0).status_code == 200
    assert claim(client)["state"] == "decided"
    assert pay(client, 0).status_code == 409


def test_sign_off_needs_a_waiting_claim_and_a_known_handler(client):
    start(client)
    assert sign_off(client).status_code == 409
    decide(client, payout=2000)
    assert sign_off(client, "HND-99").status_code == 404
    assert claim(client)["state"] == "waiting_for_sign_off"


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("approve", 0), ("decline", 50), ("refer", 50), ("approve", -5), ("maybe", 0)],
)
def test_a_badly_formed_decision_is_refused(client, decision, payout):
    start(client)
    assert decide(client, decision, payout).status_code == 422
    assert claim(client)["decision"] is None


def test_a_claim_is_decided_once_and_only_after_it_starts(client):
    assert decide(client).status_code == 409
    start(client)
    assert decide(client).status_code == 200
    assert decide(client, "decline", 0).status_code == 409
    assert start(client).status_code == 409
    assert claim(client)["decision"]["decision"] == "approve"


def test_steps_need_a_started_claim_and_starting_again_clears_them(client):
    assert record(client, "get_claim").status_code == 409
    start(client)
    record(client, "get_claim")
    start(client)
    assert client.get(f"{CLAIM}/steps").json() == []
