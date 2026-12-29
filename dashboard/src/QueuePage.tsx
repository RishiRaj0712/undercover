import { loadQueue } from "./api";
import { label, money, STATE_NAMES } from "./format";
import { StateLabel } from "./StateLabel";
import type { ClaimSummary, State } from "./types";
import { usePolling } from "./usePolling";

const STATES = Object.keys(STATE_NAMES) as State[];

function Row({ claim }: Readonly<{ claim: ClaimSummary }>) {
  return (
    <tr>
      <td className="mono">
        <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
      </td>
      <td>{claim.customer_name}</td>
      <td>{label(claim.claim_type)}</td>
      <td className="muted">{claim.summary}</td>
      <td className="mono amount">{money(claim.amount_claimed)}</td>
      <td>
        <StateLabel state={claim.state} />
      </td>
      <td>{claim.decision ? label(claim.decision) : ""}</td>
    </tr>
  );
}

export function QueuePage() {
  const { data: claims, error } = usePolling(loadQueue);

  return (
    <>
      <h1>Claims queue</h1>
      {error && <p role="alert">{error}</p>}
      {!claims && !error && <p>Loading the queue</p>}
      {claims && (
        <>
          <dl className="counts">
            {STATES.map((state) => (
              <div className="panel" key={state}>
                <dt>
                  <StateLabel state={state} />
                </dt>
                <dd className="mono">
                  {claims.filter((claim) => claim.state === state).length}
                </dd>
              </div>
            ))}
          </dl>
          <div className="panel scroll">
            <table className="queue">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Customer</th>
                  <th>Type</th>
                  <th>Summary</th>
                  <th className="amount">Claimed</th>
                  <th>State</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {claims.map((claim) => (
                  <Row key={claim.claim_id} claim={claim} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
