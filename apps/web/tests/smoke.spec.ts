import { expect, test } from "@playwright/test";

test("landing page renders", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("#root")).toBeVisible();
  await expect(page.getByText("IMMO-PILOT", { exact: false }).first()).toBeVisible();
});
