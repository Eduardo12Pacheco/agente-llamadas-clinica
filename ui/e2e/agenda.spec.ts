import { expect, test } from "./fixtures";

test.use({ storageState: "e2e/.auth/recepcion.json" });

test("shows the seeded week and opens an appointment drawer", async ({ page }) => {
  await page.goto("/agenda");
  await expect(page.getByRole("heading", { name: "Agenda" })).toBeVisible();
  await expect(page.getByText("Lun–Sáb · 08:00–19:00")).toBeVisible();

  const block = page.locator('button[aria-label^="Abrir la cita"]').first();
  await expect(block).toBeVisible();
  await block.click();

  const drawer = page.getByRole("dialog");
  await expect(drawer.getByText("Detalle de la cita")).toBeVisible();
  await expect(drawer.getByText("Paciente", { exact: true })).toBeVisible();
  await expect(drawer.getByText("Servicio", { exact: true })).toBeVisible();
  await expect(drawer.getByText("Estado", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
});
