import { label, time } from "./format";
import type { Step } from "./types";

const CALLS: Record<string, string> = {
  get_claim: "Asked for the claim",
  get_policy: "Asked for the policy",
  get_claim_history: "Asked for the claim history",
  decide_claim: "Sent a decision",
  pay_claim: "Asked to pay the claim",
};

const RESULTS: Record<string, string> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_claim_history: "Read the claim history",
  decide_claim: "Recorded the decision",
  pay_claim: "Paid the claim",
};

function title({ kind, name, content }: Step) {
  if (kind === "message") return "Wrote a message";
  if (kind === "tool_call") return CALLS[name] ?? label(name);
  const refused =
    content.startsWith('{"detail"') || content.startsWith("Error");
  return refused ? "Was refused" : (RESULTS[name] ?? label(name));
}

export function Steps({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {steps.length === 0 && <p className="muted">No steps yet.</p>}
      <ol className="plain steps">
        {steps.map((step) => (
          <li key={step.step_id}>
            <details>
              <summary>
                {title(step)}{" "}
                <span className="muted mono">{time(step.recorded_at)}</span>
              </summary>
              <p className="content">{step.content}</p>
            </details>
          </li>
        ))}
      </ol>
    </section>
  );
}
