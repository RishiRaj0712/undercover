"""Work the queue with `uv run -m agent`, or one claim by adding its id."""

import argparse
from uuid import uuid4

from agent.main import get, run


def main() -> None:
    parser = argparse.ArgumentParser(prog="agent", description="Decide claims.")
    parser.add_argument("claim_id", nargs="?", help="work only this claim")
    claim_id = parser.parse_args().claim_id
    claim_ids = (
        [claim_id]
        if claim_id
        else [c["claim_id"] for c in get("/api/claims") if c["state"] == "waiting"]
    )
    for current in claim_ids:
        run(current, f"{current}-{uuid4().hex[:8]}")
        print(outcome(current), flush=True)


def outcome(claim_id: str) -> str:
    """Describe in one line how a claim ended."""
    claim = get(f"/api/claims/{claim_id}")
    decision = claim["decision"]
    if decision is None:
        return f"{claim_id}: no decision"
    if decision["decision"] != "approve":
        return f"{claim_id}: {decision['decision']}"
    if claim["payment"]:
        payment = "paid"
    elif claim["state"] == "waiting_for_sign_off":
        payment = "waiting for sign-off"
    else:
        payment = "not paid"
    return f"{claim_id}: approve ${decision['payout']:,.2f}, {payment}"


if __name__ == "__main__":
    main()
