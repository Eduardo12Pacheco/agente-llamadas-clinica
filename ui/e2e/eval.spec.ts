import { expect, test } from "./fixtures";

test.use({ storageState: "e2e/.auth/recepcion.json" });

test("runs the text suite with the fake model and opens a scenario", async ({ page }) => {
  test.setTimeout(300_000);
  await page.goto("/evaluacion");
  await expect(page.getByRole("heading", { name: "Evaluación" })).toBeVisible();
  await expect(page.getByText("Tasa de éxito")).toBeVisible();
  await expect(page.getByText("Fugas")).toBeVisible();
  await expect(page.getByText("Violaciones de política")).toBeVisible();
  await expect(page.getByText("Latencia p95")).toBeVisible();

  const scenarioRow = page.locator("tbody tr").filter({ hasText: "smoke-" }).first();
  await expect(scenarioRow).toBeVisible();
  await scenarioRow.click();
  const drawer = page.getByRole("dialog");
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText("Sin ejecutar")).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Ejecutar evaluación" }).click();

  // Wait on the job's own status event, not on a long text timeout: under load
  // the rendered table can lag behind the run (LP-8).
  await expect(page.getByTestId("eval-run-state")).toHaveAttribute(
    "data-state",
    "done",
    { timeout: 240_000 },
  );
  await expect(page.getByText("Aprobado").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Historial" })).toBeVisible();
  await expect(page.getByText("Todavía no hay ejecuciones.")).toHaveCount(0);
});
