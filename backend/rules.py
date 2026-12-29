"""Where each claim stands."""

import json
import sqlite3

from backend.db import fetch_one
from backend.models import Claim, Decision, Payment, SignOff, State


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
