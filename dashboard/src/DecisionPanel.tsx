import { dateTime, label, money } from "./format";
import type { Claim } from "./types";

function payment(claim: Claim) {
  if (claim.payment) {
    const { amount, paid_at } = claim.payment;
    return `${money(amount)} paid on ${dateTime(paid_at)}`;
  }
  return claim.state === "waiting_for_sign_off"
    ? "Blocked until a handler signs off"
    : "Not paid";
}

export function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, sign_off: signOff } = claim;

  return (
    <section className="panel">
      <h2>Decision</h2>
      {decision ? (
        <>
          <p className="outcome">{label(decision.decision)}</p>
          <p>{decision.reason}</p>
          <dl className="facts">
            <dt>Policy section</dt>
            <dd>{decision.policy_section}</dd>
            <dt>Decided</dt>
            <dd>{dateTime(decision.decided_at)}</dd>
            {decision.decision === "approve" && (
              <>
                <dt>Payout</dt>
                <dd className="mono">{money(decision.payout)}</dd>
                <dt>Payment</dt>
                <dd>{payment(claim)}</dd>
              </>
            )}
            {signOff && (
              <>
                <dt>Signed off</dt>
                <dd>
                  {signOff.handler_name}, {dateTime(signOff.signed_off_at)}
                </dd>
              </>
            )}
          </dl>
        </>
      ) : (
        <p className="muted">No decision yet.</p>
      )}
    </section>
  );
}
