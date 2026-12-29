import { expect, test } from "@playwright/test";

test("the queue shows all 25 claims in order", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(page.locator("tbody a").first()).toHaveText("CLM-1001");
  await expect(page.locator("tbody a").last()).toHaveText("CLM-1025");
});
