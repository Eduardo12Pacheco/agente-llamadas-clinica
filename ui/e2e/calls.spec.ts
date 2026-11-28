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
    await expect(page.getByText("Identidad")).toBeVisible();
    await context.getByRole("tab", { name: "Ticket" }).click();
    await expect(page.getByText("Ticket", { exact: true })).toBeVisible();

    await writeJson(api, `/calls/${callId}/hangup`);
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
