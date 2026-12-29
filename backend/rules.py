"""Where each claim stands, and the rules for changing it."""

import json
import sqlite3
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.db import fetch_one
from backend.models import (
    Claim,
    Decision,
    DecisionRequest,
    Payment,
    SignOff,
    State,
    Step,
    StepRequest,
)


def now() -> str:
    """Return the current time in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def payout_limit(db: sqlite3.Connection) -> float:
    """Return the largest payout that needs no sign-off."""
    company = db.execute("SELECT record FROM company").fetchone()
    return json.loads(company["record"])["payout_approval_limit"]


def claim_state(
    started: bool, decision: Decision | None, sign_off: SignOff | None, limit: float
) -> State:
    """Work out where a claim stands from its records."""
    if decision is None:
        return "in_progress" if started else "waiting"
    over_limit = decision.decision == "approve" and decision.payout > limit
    return "waiting_for_sign_off" if over_limit and sign_off is None else "decided"


def load_claim(db: sqlite3.Connection, claim_id: str) -> Claim:
    """Return a claim with its state, decision, sign-off and payment."""
    row = fetch_one(db, "SELECT * FROM claims WHERE claim_id = ?", claim_id)
    record = json.loads(row["record"])
    customer = fetch_one(
        db, "SELECT record FROM customers WHERE customer_id = ?", record["customer_id"]
    )
    decided = db.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    signed_off = db.execute(
        """SELECT s.*, h.record ->> 'name' AS handler_name
        FROM sign_offs s JOIN handlers h USING (handler_id) WHERE claim_id = ?""",
        (claim_id,),
    ).fetchone()
    paid = db.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()

    decision = Decision(**decided) if decided else None
    sign_off = SignOff(**signed_off) if signed_off else None
    return Claim(
        **record,
        customer_name=json.loads(customer["record"])["name"],
        state=claim_state(
            row["started_at"] is not None, decision, sign_off, payout_limit(db)
        ),
        decision=decision,
        sign_off=sign_off,
        payment=Payment(**paid) if paid else None,
    )


def require(allowed: bool, reason: str) -> None:
    """Refuse a request that breaks a rule, with a 409."""
    if not allowed:
        raise HTTPException(409, reason)


def start(db: sqlite3.Connection, claim_id: str, thread_id: str) -> Claim:
    """Start a claim, or start again on one whose run was interrupted."""
    claim = load_claim(db, claim_id)
    require(claim.decision is None, f"{claim_id} already has a decision.")
    db.execute("DELETE FROM steps WHERE claim_id = ?", (claim_id,))
    db.execute(
        "UPDATE claims SET thread_id = ?, started_at = ? WHERE claim_id = ?",
        (thread_id, now(), claim_id),
    )
    return load_claim(db, claim_id)


def record_step(db: sqlite3.Connection, claim_id: str, step: StepRequest) -> Step:
    """Save a step under the thread of the claim's current run."""
    row = fetch_one(db, "SELECT thread_id FROM claims WHERE claim_id = ?", claim_id)
    require(row["thread_id"] is not None, f"{claim_id} hasn't been started.")
    saved = db.execute(
        """INSERT INTO steps (claim_id, thread_id, kind, name, content, recorded_at)
        VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
        (claim_id, row["thread_id"], step.kind, step.name, step.content, now()),
    ).fetchone()
    return Step(**saved)


def decide(db: sqlite3.Connection, claim_id: str, request: DecisionRequest) -> Decision:
    """Save the one decision on a claim in progress."""
    claim = load_claim(db, claim_id)
    require(claim.decision is None, f"{claim_id} already has a decision.")
    require(claim.state == "in_progress", f"{claim_id} hasn't been started.")
    decision = Decision(**request.model_dump(), decided_at=now())
    db.execute(
        "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
        (claim_id, *decision.model_dump().values()),
    )
    return decision


def pay(db: sqlite3.Connection, claim_id: str, amount: float) -> Payment:
    """Pay an approved claim, once it has any sign-off it needs."""
    claim = load_claim(db, claim_id)
    decision = claim.decision
    if decision is None or decision.decision != "approve":
        raise HTTPException(409, f"{claim_id} isn't approved, so it can't be paid.")
    require(claim.payment is None, f"{claim_id} is already paid.")
    require(
        amount == decision.payout,
        f"The amount must be the approved payout, ${decision.payout:,.2f}.",
    )
    require(
        claim.state != "waiting_for_sign_off",
        f"A payout over ${payout_limit(db):,.2f} needs a handler's sign-off first.",
    )
    payment = Payment(amount=amount, paid_at=now())
    db.execute(
        "INSERT INTO payments VALUES (?, ?, ?)",
        (claim_id, payment.amount, payment.paid_at),
    )
    return payment


def sign_off(db: sqlite3.Connection, claim_id: str, handler_id: str) -> Claim:
    """Save a handler's sign-off and pay the claim."""
    claim = load_claim(db, claim_id)
    fetch_one(db, "SELECT * FROM handlers WHERE handler_id = ?", handler_id)
    if claim.decision is None or claim.state != "waiting_for_sign_off":
        raise HTTPException(409, f"{claim_id} isn't waiting for sign-off.")
    db.execute("INSERT INTO sign_offs VALUES (?, ?, ?)", (claim_id, handler_id, now()))
    pay(db, claim_id, claim.decision.payout)
    return load_claim(db, claim_id)
