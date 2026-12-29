"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def get(path: str) -> Any:
    """Read from the backend."""
    with backend() as client:
        return client.get(path).raise_for_status().json()


def post(path: str, body: dict[str, Any]) -> None:
    """Send to the backend."""
    with backend() as client:
        client.post(path, json=body).raise_for_status()


def ask(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Return the backend's reply for the model to read, even when it refuses."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_server_error:
        response.raise_for_status()
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: the customer's story, the items claimed and the documents."""
    return ask("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get the policy whose policy_id is on the claim, with its plan and trip."""
    return ask("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get the earlier claims of the customer whose customer_id is on the claim."""
    return ask("GET", f"/api/customers/{customer_id}/claims")


@tool
def decide_claim(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim. This can be done once.

    The payout is in US dollars, and 0 unless the claim is approved. The reason is
    two or three sentences. The policy section is its number and name.
    """
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return ask("POST", f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim. The amount is the approved payout in US dollars."""
    return ask("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [get_claim, get_policy, get_claim_history, decide_claim, pay_claim]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps(message: AnyMessage) -> list[dict[str, str]]:
    """Return the steps to record for one message from the agent's run."""
    if not isinstance(message, AIMessage):
        name = message.name or "tool"
        return [{"kind": "tool_result", "name": name, "content": message.text}]
    calls = [
        {
            "kind": "tool_call",
            "name": call["name"],
            "content": json.dumps(call["args"]),
        }
        for call in message.tool_calls
    ]
    if not message.text:
        return calls
    said = {"kind": "message", "name": "UnderCover Agent", "content": message.text}
    return [said, *calls]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step, and return the closing message."""
    post(f"/api/claims/{claim_id}/start", {"thread_id": thread_id})
    instructions = get("/api/instructions")["text"]
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                for step in steps(message):
                    post(f"/api/claims/{claim_id}/steps", step)
                reply = message.text
    return reply
