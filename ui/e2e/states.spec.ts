import type { Route } from "@playwright/test";
import { expect, test } from "./fixtures";

test.use({ storageState: "e2e/.auth/recepcion.json" });

async function holdRoute(route: Route, payload: unknown, delayMs = 1200): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, delayMs));
  await route.fulfill({ json: payload });
}

async function mockError(route: Route): Promise<void> {
  await route.fulfill({
    status: 500,
    contentType: "application/json",
    body: JSON.stringify({ detail: "boom" }),
  });
}

test.describe("list and detail states", () => {
  test("calls list renders loading then empty", async ({ page }) => {
    await page.route(/\/api\/v1\/calls(\?.*)?$/, (route) => holdRoute(route, []));
    await page.goto("/llamadas");
    await expect(page.locator('[aria-busy="true"]').first()).toBeVisible();
    await expect(page.getByText("No hay llamadas en vivo.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Abrir el simulador" })).toBeVisible();
  });

  test("calls list renders an error banner with retry", async ({ page }) => {
    await page.route(/\/api\/v1\/calls(\?.*)?$/, mockError);
    await page.goto("/llamadas");
    await expect(page.getByRole("alert")).toContainText("No se pudieron cargar las llamadas.");
    await expect(page.getByRole("button", { name: "Reintentar" })).toBeVisible();
  });

  test("approvals renders loading, empty and error", async ({ page }) => {
    await page.route(/\/api\/v1\/approvals(\?.*)?$/, (route) => holdRoute(route, []));
    await page.goto("/aprobaciones");
    await expect(page.locator('[aria-busy="true"]').first()).toBeVisible();
    await expect(page.getByText("No hay aprobaciones pendientes.")).toBeVisible();

    await page.unroute(/\/api\/v1\/approvals(\?.*)?$/);
    await page.route(/\/api\/v1\/approvals(\?.*)?$/, mockError);
    await page.goto("/aprobaciones");
    await expect(page.getByRole("alert")).toContainText("No se pudieron cargar las aprobaciones.");
  });

  test("agenda renders empty and error states", async ({ page }) => {
    await page.route(/\/api\/v1\/appointments(\?.*)?$/, (route) => route.fulfill({ json: [] }));
    await page.goto("/agenda");
    await expect(page.getByText("No hay citas en esta semana.")).toBeVisible();

    await page.unroute(/\/api\/v1\/appointments(\?.*)?$/);
    await page.route(/\/api\/v1\/appointments(\?.*)?$/, mockError);
    await page.goto("/agenda");
    await expect(page.getByRole("alert")).toContainText("No se pudo cargar la agenda.");
  });

  test("traces show an error state", async ({ page }) => {
    await page.route(/\/api\/v1\/traces(\?.*)?$/, mockError);
    await page.goto("/trazas");
    await expect(page.getByRole("alert")).toContainText("No se pudieron cargar las trazas.");
  });

  test("audit shows an error state", async ({ page }) => {
    await page.route(/\/api\/v1\/audit(\?.*)?$/, mockError);
    await page.goto("/auditoria");
    await expect(page.getByRole("alert")).toContainText("No se pudieron cargar los eventos.");
  });
});

test("command palette and keyboard navigation work", async ({ page }) => {
  await page.goto("/llamadas");
  await expect(page.getByRole("heading", { name: "Llamadas" })).toBeVisible();

  await page.getByRole("button", { name: "Abrir la paleta de comandos" }).click();
  await expect(page.getByRole("dialog", { name: "Paleta de comandos" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Paleta de comandos" })).toBeHidden();

  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Paleta de comandos" })).toBeVisible();
  await page.getByRole("option", { name: "Agenda" }).click();
  await expect(page).toHaveURL(/\/agenda$/);

  await page.keyboard.press("Tab");
  await expect(page.locator(":focus")).toBeVisible();
});
