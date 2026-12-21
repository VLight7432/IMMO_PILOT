import { expect, test } from "@playwright/test";
import dotenv from "dotenv";

dotenv.config({ path: ".env.e2e" });

test("dedicated account can sign in", async ({ page }) => {
  const email = process.env.E2E_TEST_EMAIL;
  const password = process.env.E2E_TEST_PASSWORD;
  if (!email || !password || password === "mot-de-passe-du-compte") {
    throw new Error("E2E_TEST_EMAIL and E2E_TEST_PASSWORD must be set for authenticated tests.");
  }

  await page.goto("/");
  await page.getByRole("button", { name: "Se connecter" }).first().click();
  await page.getByPlaceholder("Email").fill(email);
  await page.getByPlaceholder(/Mot de passe/).fill(password);
  await page.getByRole("button", { name: /Se connecter/ }).last().click();

  await expect(page.getByText("Tableau de bord", { exact: false }).first()).toBeVisible({
    timeout: 30_000,
  });
});
