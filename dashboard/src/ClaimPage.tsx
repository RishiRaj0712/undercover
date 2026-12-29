import { useCallback } from "react";
import { loadClaimFile } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { date, label, money } from "./format";
import { SignOff } from "./SignOff";
import { StateLabel } from "./StateLabel";
import { Steps } from "./Steps";
import type { Claim, Policy, PreviousClaim } from "./types";
import { usePolling } from "./usePolling";

function Story({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>What happened</h2>
      <blockquote>{claim.story}</blockquote>
      <dl className="facts">
        <dt>Incident</dt>
        <dd>
          {date(claim.incident_date)}, {claim.incident_location}
        </dd>
        <dt>Filed</dt>
        <dd>{date(claim.submitted_on)}</dd>
      </dl>
    </section>
  );
}

function Items({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Items claimed</h2>
      <table>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td className="muted">{label(item.category)}</td>
              <td className="mono amount">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2}>Total claimed</th>
            <td className="mono amount">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

function Documents({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Documents</h2>
      <ul className="plain">
        {claim.documents.map((document) => (
          <li key={document.name}>
            <h3>{document.name}</h3>
            <p>{document.content}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  const { trip } = policy;
  return (
    <section className="panel">
      <h2>Policy</h2>
      <dl className="facts">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{label(policy.plan)}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_ons.map(label).join(", ") || "None"}</dd>
        <dt>Bought</dt>
        <dd>{date(policy.purchased_on)}</dd>
        <dt>Trip</dt>
        <dd>{trip.destination}</dd>
        <dt>Dates</dt>
        <dd>
          {date(trip.departs_on)} to {date(trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
      </dl>
    </section>
  );
}

function History({ history }: Readonly<{ history: PreviousClaim[] }>) {
  return (
    <section className="panel">
      <h2>Earlier claims</h2>
      {history.length === 0 && <p className="muted">None.</p>}
      <ul className="plain">
        {history.map((claim) => (
          <li key={claim.claim_id}>
            <h3 className="mono">{claim.claim_id}</h3>
            <p>{claim.summary}</p>
            <p className="muted">
              Filed {date(claim.filed_on)}. {label(claim.outcome)},{" "}
              {money(claim.amount_paid)} paid.
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(() => loadClaimFile(claimId), [claimId]);
  const { data: file, error } = usePolling(load);

  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      {error && <p role="alert">{error}</p>}
      {!file && !error && <p>Loading the claim</p>}
      {file && (
        <>
          <div className="title">
            <h1>
              <span className="mono">{claimId}</span> {file.claim.customer_name}
            </h1>
            <StateLabel state={file.claim.state} />
          </div>
          <p className="muted">
            {label(file.claim.claim_type)}. {file.claim.summary}.
          </p>
          <div className="columns">
            <div className="stack">
              <Story claim={file.claim} />
              <Items claim={file.claim} />
              <Documents claim={file.claim} />
              <PolicyPanel policy={file.policy} />
              <History history={file.history} />
            </div>
            <div className="stack">
              <DecisionPanel claim={file.claim} />
              {file.claim.state === "waiting_for_sign_off" &&
                file.claim.decision && (
                  <SignOff
                    claimId={claimId}
                    payout={file.claim.decision.payout}
                  />
                )}
              <Steps steps={file.steps} />
            </div>
          </div>
        </>
      )}
    </>
  );
}
