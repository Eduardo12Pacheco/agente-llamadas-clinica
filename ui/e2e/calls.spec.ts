import type { APIRequestContext } from "@playwright/test";
import { expect, test } from "./fixtures";
import {
  API_URL,
  startScenario,
  waitForCallEnded,
  writeJson,
} from "./support/demoServer";

test.use({ storageState: "e2e/.auth/recepcion.json" });

async function callerLabel(api: APIRequestContext, callId: string): Promise<string> {
  const response = await api.get(`${API_URL}/calls/${callId}`);
  if (!response.ok()) return "Desconocido";
  const body = (await response.json()) as { patient_id: string | null };
  if (!body.patient_id) return "Desconocido";
  const patient = await api.get(`${API_URL}/patients/${body.patient_id}`);
  if (!patient.ok()) return "Desconocido";
  const record = (await patient.json()) as { full_name: string };
  return record.full_name;
}

test.describe("Llamadas", () => {
  test("shows a live scenario call with transcript and context panes", async ({
    page,
    apiAs,
  }) => {
    const api = await apiAs("recepcion");
    const callId = await startScenario(api, "agendar-limpieza");

    await page.goto("/llamadas");
    const row = page.locator('ul[aria-label="Llamadas"] button').first();
    await expect(row).toBeVisible();
    await row.click();

    await expect(page.getByRole("heading", { name: /Desconocido/ }).first()).toBeVisible();
    await expect(page.getByText("Hola, quiero agendar una limpieza dental")).toBeVisible();
    await expect(page.getByRole("tab", { name: "En vivo" })).toHaveAttribute("aria-selected", "true");

    const context = page.getByRole("tablist").last();
    await expect(context.getByRole("tab", { name: "Paciente" })).toBeVisible();
    await context.getByRole("tab", { name: "Agente" }).click();
    await expect(page.getByText("Identidad", { exact: true })).toBeVisible();
    await context.getByRole("tab", { name: "Ticket" }).click();
    await expect(page.getByText("Ticket", { exact: true })).toBeVisible();

    await writeJson(api, `/calls/${callId}/hangup`);
  });

  test("seeded history call shows the strip, waterfall and decision chips", async ({ page }) => {
    await page.goto("/llamadas");
    await page.getByRole("tab", { name: "Historial" }).click();
    const seeded = page
      .locator('ul[aria-label="Llamadas"] button', {
        hasText: "Los sábados atendemos de ocho de la mañana",
      })
      .first();
    await expect(seeded).toBeVisible();
    await seeded.click();

    await expect(page.getByRole("heading", { name: "Desconocido" }).first()).toBeVisible();
    const strip = page.getByTestId("call-strip");
    await expect(strip).toBeVisible();
    await expect(strip).toHaveAttribute("data-state", "ended");
    await expect(strip).toContainText("Finalizada");
    await expect(strip).toContainText("1 min 45 s");
    await expect(strip.getByTitle(/envolvente determinista/i)).toBeVisible();
    await expect(strip.getByLabel("Nivel del paciente")).toBeVisible();
    await expect(strip.getByLabel("Nivel del agente")).toBeVisible();

    await expect(page.getByText(/1\.er audio [\d.,]+ (ms|s)/).first()).toBeVisible();
    await expect(page.getByText("Guard de entrada ✓")).toBeVisible();
    await expect(page.getByText("Intención: Horarios")).toBeVisible();
    await expect(page.getByText("Identidad pendiente")).toBeVisible();
    await expect(page.getByText("Consultar citas · Requiere identidad")).toBeVisible();
    await expect(page.getByText("Guard de salida ✓")).toBeVisible();
    await expect(page.getByText("Identidad requerida · Consultar citas bloqueada")).toBeVisible();

    await expect(page.getByText("Verificación de identidad")).toBeVisible();
    await expect(page.getByText("Intentos restantes: 3 de 3")).toBeVisible();
    await expect(page.getByText("get_my_appointments · requiere identidad")).toBeVisible();

    const traceLink = page.getByRole("link", { name: /Consultar citas · Requiere identidad/ });
    await expect(traceLink).toHaveAttribute("href", /\/trazas\?call=.+&trace=\d+/);
    await traceLink.click();
    await expect(page).toHaveURL(/\/trazas\?call=.+&trace=\d+/);
    await expect(page.getByRole("heading", { name: "Trazas" }).first()).toBeVisible();
    await expect(page.getByText("Modelo demo · determinista").first()).toBeVisible();
  });

  test("opens a finished call from history with latency chips", async ({
    page,
    apiAs,
  }) => {
    const api = await apiAs("recepcion");
    const callId = await startScenario(api, "precios-y-horarios");
    await waitForCallEnded(api, callId);
    const label = await callerLabel(api, callId);

    await page.goto("/llamadas");
    await page.getByRole("tab", { name: "Historial" }).click();
    const row = page.locator('ul[aria-label="Llamadas"] button').first();
    await expect(row).toContainText(label);
    await row.click();

    await expect(page.getByRole("heading", { name: label }).first()).toBeVisible();
    await expect(page.getByText("¿Cuánto cuesta una limpieza dental", { exact: false })).toBeVisible();
    await expect(page.getByText(/1\.er audio [\d.,]+ (ms|s)/).first()).toBeVisible();
    await expect(page.getByText("Resumen")).toBeVisible();
  });
});
