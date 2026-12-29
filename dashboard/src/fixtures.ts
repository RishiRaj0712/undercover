import { vi } from "vitest";
import type { Claim } from "./types";

export const claim: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled",
  story: "My flight home from Rome was canceled.",
  items: [{ description: "Hotel", category: "accommodation", amount: 1250 }],
  amount_claimed: 1250,
  documents: [
    { name: "Hotel receipt", type: "receipt", content: "Total paid: $1,250." },
  ],
  state: "waiting",
  decision: null,
  sign_off: null,
  payment: null,
};

export const approval: Claim = {
  ...claim,
  state: "waiting_for_sign_off",
  decision: {
    decision: "approve",
    payout: 1250,
    reason: "The delay passed the waiting period.",
    policy_section: "3. Trip Delay",
    decided_at: "2026-12-29T10:00:00+00:00",
  },
};

export const summary = (values: Partial<Claim>) => ({
  ...claim,
  ...values,
  decision: values.decision?.decision ?? null,
});

const RECORDS: Record<string, unknown> = {
  "/api/claims/CLM-1001/steps": [],
  "/api/handlers": [
    { handler_id: "HND-01", name: "Dana Whitfield" },
    { handler_id: "HND-02", name: "Marcus Oyelaran" },
  ],
  "/api/policies/POL-2001": {
    policy_id: "POL-2001",
    plan: "premium",
    add_ons: ["electronics_plus"],
    purchased_on: "2026-04-22",
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
    travelers: ["Maya Patel"],
  },
  "/api/customers/CUS-3001/claims": [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      summary: "Checked bag arrived late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

/** Answers each API path with a record, and any other path with a 404. */
export function stubBackend(records: Record<string, unknown>) {
  const all = { ...RECORDS, ...records };
  const fetch = vi.fn((path: string) =>
    Promise.resolve(
      path in all
        ? Response.json(all[path])
        : Response.json({ detail: "That was not found." }, { status: 404 }),
    ),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
