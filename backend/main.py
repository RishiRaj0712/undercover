"""The UnderCover backend."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend import rules
from backend.db import BACKEND, DATA, Database, database_path, fetch_one, seed
from backend.models import (
    Claim,
    ClaimSummary,
    Decision,
    DecisionRequest,
    Handler,
    Instructions,
    Payment,
    PaymentRequest,
    Policy,
    PreviousClaim,
    SignOffRequest,
    StartRequest,
    Step,
    StepRequest,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not database_path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Database) -> list[ClaimSummary]:
    """List the claims in queue order, with where each one stands."""
    rows = db.execute("SELECT claim_id FROM claims ORDER BY position").fetchall()
    claims = [rules.load_claim(db, row["claim_id"]) for row in rows]
    return [
        ClaimSummary(
            **claim.model_dump(exclude={"decision"}),
            decision=claim.decision.decision if claim.decision else None,
        )
        for claim in claims
    ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Database) -> Claim:
    """Get one claim in full, with its decision, sign-off and payment."""
    return rules.load_claim(db, claim_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Database) -> list[Step]:
    """List the steps the agent has taken on a claim, in order."""
    rules.load_claim(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    )
    return [Step(**row) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, request: StartRequest, db: Database) -> Claim:
    """Start work on a claim, under the thread id of the agent's run."""
    return rules.start(db, claim_id, request.thread_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, request: StepRequest, db: Database) -> Step:
    """Record a step the agent has taken on a claim."""
    return rules.record_step(db, claim_id, request)


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, request: DecisionRequest, db: Database) -> Decision:
    """Record the decision on a claim, with a payout of 0 unless it is approved."""
    return rules.decide(db, claim_id, request)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, request: PaymentRequest, db: Database) -> Payment:
    """Pay an approved claim its exact payout."""
    return rules.pay(db, claim_id, request.amount)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, request: SignOffRequest, db: Database) -> Claim:
    """Sign off a payout over the limit as a handler, and pay it."""
    return rules.sign_off(db, claim_id, request.handler_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Database) -> Policy:
    """Get a policy, with its plan, add-ons, trip and travelers."""
    row = fetch_one(db, "SELECT record FROM policies WHERE policy_id = ?", policy_id)
    return Policy(**json.loads(row["record"]))


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Database) -> list[PreviousClaim]:
    """List a customer's earlier claims."""
    row = fetch_one(
        db, "SELECT record FROM customers WHERE customer_id = ?", customer_id
    )
    return [
        PreviousClaim(**claim) for claim in json.loads(row["record"])["previous_claims"]
    ]


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Database) -> list[Handler]:
    """List the claims handlers."""
    rows = db.execute("SELECT record FROM handlers ORDER BY handler_id")
    return [Handler(**json.loads(row["record"])) for row in rows]


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions, which include the policy wording."""
    instructions = (BACKEND / "instructions.md").read_text(encoding="utf-8")
    wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")
    return Instructions(text=f"{instructions}\n{wording}")
