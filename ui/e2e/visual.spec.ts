import { expect, test } from "./fixtures";

test.use({ storageState: "e2e/.auth/recepcion.json" });

const CALLS = [
  {
    id: "11111111-1111-4111-8111-111111111111",
    channel: "browser",
    started_at: "2026-12-01T08:50:00-05:00",
    duration_ms: 93_000,
    owner: "bot",
    status: "ended",
    patient_id: "P0003",
    patient_name: "Paciente Demo Tres",
    verified: true,
    last_text: "Listo. Su cita quedó agendada.",
    latency_p50_ms: 940,
  },
  {
    id: "22222222-2222-4222-8222-222222222222",
    channel: "sip",
    started_at: "2026-12-01T08:30:00-05:00",
    duration_ms: 61_000,
    owner: "human",
    status: "handoff",
    patient_id: "P0001",
    patient_name: "Paciente Demo Uno",
    verified: true,
    last_text: "Le comunico con recepción, un momento por favor.",
    latency_p50_ms: 1_120,
  },
  {
    id: "33333333-3333-4333-8333-333333333333",
    channel: "twilio",
    started_at: "2026-12-01T08:10:00-05:00",
    duration_ms: 42_000,
    owner: "bot",
    status: "ended",
    patient_id: null,
    patient_name: null,
    verified: false,
    last_text: "Puede cancelar o reprogramar sin costo hasta 24 horas antes.",
    latency_p50_ms: 1_310,
  },
];

test.describe("visual regression (Linux only)", () => {
  test.skip(process.platform !== "linux", "screenshots are compared on Linux only");

  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("clinic-theme", "light"));
  });

  test("Llamadas history", async ({ page }) => {
    await page.route(/\/api\/v1\/calls(\?.*)?$/, (route) => route.fulfill({ json: CALLS }));
    await page.goto("/llamadas");
    await page.getByRole("tab", { name: "Historial" }).click();
    await expect(page.getByRole("button", { name: /Paciente Demo Uno/ })).toBeVisible();
    await expect(page).toHaveScreenshot("llamadas-light.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });

  test("Simulador idle", async ({ page }) => {
    await page.goto("/simulador");
    await expect(page.getByRole("heading", { name: "Simulador de llamada" })).toBeVisible();
    await expect(page.getByText("Escenarios", { exact: true })).toBeVisible();
    await expect(page).toHaveScreenshot("simulador-light.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });

  test("Aprobaciones empty", async ({ page }) => {
    await page.route(/\/api\/v1\/approvals(\?.*)?$/, (route) => route.fulfill({ json: [] }));
    await page.goto("/aprobaciones");
    await expect(page.getByText("No hay aprobaciones pendientes.")).toBeVisible();
    await expect(page).toHaveScreenshot("aprobaciones-light.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });

  test("Ajustes", async ({ page }) => {
    await page.goto("/ajustes");
    await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
    await expect(page.getByText("book_appointment")).toBeVisible();
    await expect(page).toHaveScreenshot("ajustes-light.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.002,
    });
  });
});
