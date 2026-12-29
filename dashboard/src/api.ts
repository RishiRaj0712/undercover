import type {
  Claim,
  ClaimFile,
  ClaimSummary,
  Handler,
  Policy,
  PreviousClaim,
  Step,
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
  const [policy, history, steps] = await Promise.all([
    request(`/policies/${claim.policy_id}`),
    request(`/customers/${claim.customer_id}/claims`),
    request(`/claims/${claimId}/steps`),
  ]);
  return {
    claim,
    policy: policy as Policy,
    history: history as PreviousClaim[],
    steps: steps as Step[],
  };
}

export async function loadHandlers() {
  return (await request("/handlers")) as Handler[];
}

export async function signOff(claimId: string, handlerId: string) {
  await request(`/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
}

export async function loadInstructions() {
  return ((await request("/instructions")) as { text: string }).text;
}
