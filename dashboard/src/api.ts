import type {
  Claim,
  ClaimFile,
  ClaimSummary,
  Policy,
  PreviousClaim,
} from "./types";

const UNREACHABLE = "The backend can't be reached. Trying again.";

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`/api${path}`, init).catch(() => null);
  if (!response || response.status >= 500) throw new Error(UNREACHABLE);
  const body: unknown = await response.json();
  if (!response.ok) throw new Error((body as { detail: string }).detail);
  return body;
}

export async function loadQueue() {
  return (await request("/claims")) as ClaimSummary[];
}

export async function loadClaimFile(claimId: string): Promise<ClaimFile> {
  const claim = (await request(`/claims/${claimId}`)) as Claim;
  const [policy, history] = await Promise.all([
    request(`/policies/${claim.policy_id}`),
    request(`/customers/${claim.customer_id}/claims`),
  ]);
  return {
    claim,
    policy: policy as Policy,
    history: history as PreviousClaim[],
  };
}

export async function loadInstructions() {
  return ((await request("/instructions")) as { text: string }).text;
}
