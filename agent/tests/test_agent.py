import json
import sys

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as command
from agent import main

CLAIM = "CLM-1001"


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies and keeps what it was sent."""

    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


def call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": name}])


def decide(decision, payout, claim_id=CLAIM):
    return call(
        "decide_claim",
        claim_id=claim_id,
        decision=decision,
        payout=payout,
        reason="A test decision. It has two sentences.",
        policy_section="3. Trip Delay",
    )


def stub(*replies):
    return StubModel(messages=iter(replies), seen=[])


def claim(client, claim_id=CLAIM):
    return client.get(f"/api/claims/{claim_id}").json()


def test_an_approval_is_paid_and_each_step_recorded(client):
    llm = stub(
        call("get_claim", claim_id=CLAIM),
        call("get_policy", policy_id="POL-2001"),
        call("get_claim_history", customer_id="CUS-3001"),
        decide("approve", 420.0),
        call("pay_claim", claim_id=CLAIM, amount=420.0),
        AIMessage(content="Approved and paid."),
    )
    assert main.run(CLAIM, "thread-1", llm) == "Approved and paid."
    assert claim(client)["payment"]["amount"] == 420

    instructions = client.get("/api/instructions").json()["text"]
    assert llm.seen[0][0].text == instructions
    steps = client.get(f"/api/claims/{CLAIM}/steps").json()
    assert {step["thread_id"] for step in steps} == {"thread-1"}
    names = [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "decide_claim",
        "pay_claim",
    ]
    assert [(step["kind"], step["name"]) for step in steps] == [
        (kind, name) for name in names for kind in ("tool_call", "tool_result")
    ] + [("message", "UnderCover Agent")]
    assert json.loads(steps[0]["content"]) == {"claim_id": CLAIM}
    assert "Meridian Air" in steps[1]["content"]


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_a_decline_or_referral_pays_nothing(client, decision):
    main.run(CLAIM, "thread-1", stub(decide(decision, 0), AIMessage(content="Done.")))
    assert claim(client)["state"] == "decided"
    assert claim(client)["decision"]["decision"] == decision
    assert claim(client)["payment"] is None


def test_the_agent_cannot_pay_over_the_limit(client):
    llm = stub(
        decide("approve", 2500.0),
        call("pay_claim", claim_id=CLAIM, amount=2500.0),
        AIMessage(content="A handler needs to sign off."),
    )
    main.run(CLAIM, "thread-1", llm)
    assert "needs a handler's sign-off" in llm.seen[-1][-1].text
    assert claim(client)["state"] == "waiting_for_sign_off"
    assert claim(client)["payment"] is None


def test_text_beside_a_tool_call_is_recorded_first():
    message = call("get_claim", claim_id=CLAIM)
    message.content = "I'll read the claim."
    assert [step["kind"] for step in main.steps(message)] == ["message", "tool_call"]


def test_tools():
    assert [tool.name for tool in main.TOOLS] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "decide_claim",
        "pay_claim",
    ]


def test_the_command_works_the_waiting_claims_in_order(client, monkeypatch, capsys):
    client.post("/api/claims/CLM-1002/start", json={"thread_id": "earlier"})
    endings = {
        "CLM-1001": [
            decide("approve", 420.0, "CLM-1001"),
            call("pay_claim", claim_id="CLM-1001", amount=420.0),
        ],
        "CLM-1003": [decide("approve", 2500.0, "CLM-1003")],
        "CLM-1004": [decide("decline", 0, "CLM-1004")],
        "CLM-1005": [decide("approve", 90.0, "CLM-1005")],
    }
    worked = []

    def run(claim_id, thread_id):
        worked.append(claim_id)
        replies = [*endings.get(claim_id, []), AIMessage(content="Done.")]
        return main.run(claim_id, thread_id, stub(*replies))

    monkeypatch.setattr(command, "run", run)
    monkeypatch.setattr(sys, "argv", ["agent"])
    command.main()
    assert worked == ["CLM-1001", *(f"CLM-{n}" for n in range(1003, 1026))]
    assert capsys.readouterr().out.splitlines()[:5] == [
        "CLM-1001: approve $420.00, paid",
        "CLM-1003: approve $2,500.00, waiting for sign-off",
        "CLM-1004: decline",
        "CLM-1005: approve $90.00, not paid",
        "CLM-1006: no decision",
    ]


def test_the_command_works_one_claim(client, monkeypatch):
    worked = []
    monkeypatch.setattr(command, "run", lambda claim_id, _: worked.append(claim_id))
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1004"])
    command.main()
    assert worked == ["CLM-1004"]


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
