import { type APIRequestContext, expect, test } from "@playwright/test";

/** Plays the agent's part, so that no test calls a model. */
function agent(request: APIRequestContext, claimId: string) {
  const send = async (operation: string, data: object) =>
    (
      await request.post(`/api/claims/${claimId}/${operation}`, { data })
    ).status();
  return {
    start: () => send("start", { thread_id: "e2e" }),
    step: (kind: string, name: string, content: string) =>
      send("steps", { kind, name, content }),
    approve: (payout: number) =>
      send("decision", {
        decision: "approve",
        payout,
        reason: "The wording covers this claim.",
        policy_section: "7. Emergency Medical",
      }),
    pay: (amount: number) => send("payment", { amount }),
  };
}

test("the queue shows all 25 claims in order", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(page.locator("tbody a").first()).toHaveText("CLM-1001");
  await expect(page.locator("tbody a").last()).toHaveText("CLM-1025");
});

test("a handler watches the agent work a claim", async ({ page, request }) => {
  const { start, step, approve, pay } = agent(request, "CLM-1006");
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1006" }).click();
  await expect(page.getByText("No steps yet.")).toBeVisible();

  await start();
  await step("tool_call", "get_claim", '{"claim_id": "CLM-1006"}');
  await expect(page.getByText("In progress", { exact: true })).toBeVisible();
  await expect(page.getByText("Asked for the claim")).toBeVisible();

  await approve(425);
  await expect(page.getByText("Not paid")).toBeVisible();
  expect(await pay(425)).toBe(200);
  await expect(page.getByText(/^\$425\.00 paid on/)).toBeVisible();
  await expect(page.getByText("Decided", { exact: true })).toHaveCount(2);
  await expect(page.getByText("Sign-off needed")).toBeHidden();
});

test("a payment over $1,000 waits for a handler", async ({ page, request }) => {
  const { start, approve, pay } = agent(request, "CLM-1003");
  await start();
  await approve(3800);
  expect(await pay(3800)).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  await expect(
    page.getByText("Blocked until a handler signs off"),
  ).toBeVisible();
  const button = page.getByRole("button", { name: "Sign off and pay" });
  await expect(button).toBeDisabled();
  await page.getByLabel("Handler").selectOption("Dana Whitfield");
  await button.click();
  await expect(page.getByText(/^\$3,800\.00 paid on/)).toBeVisible();
  await expect(page.getByText(/^Dana Whitfield, /)).toBeVisible();
  await expect(button).toBeHidden();
});

test("the instructions are read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(page.getByText("You are the UnderCover Agent.")).toBeVisible();
  await expect(page.getByText("12. Definitions")).toBeVisible();
  await expect(
    page.locator("main").locator("input, textarea, button"),
  ).toHaveCount(0);
});
