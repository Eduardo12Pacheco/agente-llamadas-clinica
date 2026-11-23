import { expect, test } from "./fixtures";
import { startScenario, waitForCallEnded } from "./support/demoServer";

test.use({ storageState: "e2e/.auth/recepcion.json" });

test("lists the run and shows the voice spans before the graph nodes", async ({
  page,
  apiAs,
}) => {
  const api = await apiAs("recepcion");
  const callId = await startScenario(api, "precios-y-horarios");
  await waitForCallEnded(api, callId);

  await page.goto("/trazas");
  await expect(page.getByRole("heading", { name: "Trazas" }).first()).toBeVisible();
  const row = page.getByRole("button", { name: new RegExp(callId) });
  await expect(row).toBeVisible();
  await row.click();

  await expect(page.getByText("Voz", { exact: true })).toBeVisible();
  await expect(page.getByText("Grafo", { exact: true })).toBeVisible();
  await expect(page.getByText("Modelo", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(callId).first()).toBeVisible();

  const cards = page.locator("section", { has: page.getByText("Voz", { exact: true }) });
  await expect(cards.first()).toBeVisible();
});
