"""The UnderCover backend."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.db import BACKEND, DATA, Database, database_path, fetch_one, seed
from backend.models import (
    Claim,
    ClaimSummary,
    Handler,
    Instructions,
    Policy,
    PreviousClaim,
    Step,
)
from backend.rules import load_claim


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
    claims = [load_claim(db, row["claim_id"]) for row in rows]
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
    return load_claim(db, claim_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Database) -> list[Step]:
    """List the steps the agent has taken on a claim, in order."""
    load_claim(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    )
    return [Step(**row) for row in rows]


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
