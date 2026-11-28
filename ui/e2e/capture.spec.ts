import { mkdir } from "node:fs/promises";
import path from "node:path";
import type { APIRequestContext, Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { formatDuration } from "../src/lib/format";
import {
  SCREENSHOT_DIR,
  startScenario,
  waitForCallEnded,
  waitForPendingApproval,
  writeJson,
} from "./support/demoServer";

test.use({
  storageState: "e2e/.auth/recepcion.json",
  video: { mode: "on", size: { width: 1440, height: 900 } },
});

const HEADINGS: Array<{ route: string; name: string }> = [
  { route: "/llamadas", name: "Llamadas" },
  { route: "/simulador", name: "Simulador de llamada" },
  { route: "/aprobaciones", name: "Aprobaciones" },
  { route: "/agenda", name: "Agenda" },
  { route: "/auditoria", name: "Auditoría" },
  { route: "/trazas", name: "Trazas" },
  { route: "/evaluacion", name: "Evaluación" },
  { route: "/ajustes", name: "Ajustes" },
];

async function ensureEvalRun(api: APIRequestContext): Promise<void> {
  const latest = await api.get("/api/v1/eval/latest");
  if (latest.ok()) {
    const body = (await latest.json()) as { results?: unknown[] } | null;
    if (body && Array.isArray(body.results) && body.results.length > 0) return;
  }
  const started = await writeJson(api, "/eval/run", { kind: "text", model: "fake" });
  expect(started.ok()).toBeTruthy();
  await expect
    .poll(
      async () => {
        const response = await api.get("/api/v1/eval/latest");
        if (!response.ok()) return 0;
        const body = (await response.json()) as { results?: unknown[] } | null;
        return body && Array.isArray(body.results) ? body.results.length : 0;
      },
      { timeout: 120_000 },
    )
    .toBeGreaterThan(0);
}

async function assertScreen(page: Page, heading: string): Promise<void> {
  await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.getByRole("alert")).toHaveCount(0);
}

async function shoot(page: Page, name: string, theme: string): Promise<void> {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, `${name}-${theme}.png`),
    animations: "disabled",
    caret: "hide",
    fullPage: false,
  });
}

test("@capture captures every operator screen in light and dark", async ({ page, apiAs }) => {
  test.setTimeout(300_000);
  await mkdir(SCREENSHOT_DIR, { recursive: true });
  const api = await apiAs("recepcion");

  const bookingCall = await startScenario(api, "precios-y-horarios");
  await waitForCallEnded(api, bookingCall, 90_000);
  await ensureEvalRun(api);
  await startScenario(api, "cancelar-menos-24h");
  await waitForPendingApproval(api);

  // The Llamadas capture must show the seeded history (varied states and
  // realistic durations), not only the call created at capture time (LP-4).
  const listing = await api.get("/api/v1/calls?limit=100");
  expect(listing.ok()).toBeTruthy();
  const calls = (await listing.json()) as Array<{
    id: string;
    started_at: string;
    duration_ms: number | null;
    patient_name: string | null;
  }>;
  const seeded = calls.find(
    (call) =>
      typeof call.duration_ms === "number" &&
      call.duration_ms >= 60_000 &&
      call.patient_name === null &&
      call.started_at.startsWith("2026-11-"),
  );
  expect(seeded).toBeTruthy();
  const historyCall = seeded?.id as string;
  const historyDuration = formatDuration(seeded?.duration_ms ?? null);

  for (const theme of ["light", "dark"] as const) {
    await page.addInitScript((value) => {
      window.localStorage.setItem("clinic-theme", value);
    }, theme);

    await page.goto(`/llamadas/${historyCall}`);
    await page.getByRole("tab", { name: "Historial" }).click();
    await assertScreen(page, "Llamadas");
    await expect(page.getByText(historyDuration).first()).toBeVisible();
    await expect(page.getByText(historyDuration)).toHaveCount(2);
    await expect(page.getByText(/coincide con un paciente/).first()).toBeVisible();
    await expect(page.getByText("Herramientas bloqueadas hasta verificar")).toBeVisible();
    await expect(page.getByText("Se intentó")).toBeVisible();
    await expect(page.getByText(/1\.er audio [\d.,]+ (ms|s)/).first()).toBeVisible();
    await shoot(page, "llamadas", theme);

    await page.goto("/simulador");
    const scenarioCard = page.locator("li", { hasText: "Agendar una limpieza" });
    await scenarioCard.getByRole("button", { name: "Reproducir escenario" }).click();
    await expect(page.getByText("Escenario en curso: Agendar una limpieza").first()).toBeVisible();
    await expect(page.getByText(/dos turnos disponibles/)).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText(/1\.er audio [\d.,]+ (ms|s)/).first()).toBeVisible();
    await assertScreen(page, "Simulador de llamada");
    await shoot(page, "simulador", theme);

    await page.goto("/aprobaciones");
    await expect(page.getByText("Cancelar", { exact: false }).first()).toBeVisible();
    await assertScreen(page, "Aprobaciones");
    await shoot(page, "aprobaciones", theme);

    for (const screen of HEADINGS.filter((entry) =>
      ["/agenda", "/auditoria", "/trazas", "/evaluacion", "/ajustes"].includes(entry.route),
    )) {
      await page.goto(screen.route);
      if (screen.route === "/trazas") {
        // Deep-link to the booking call whose trace has the voice waterfall;
        // the first row of the generic list does not always carry voice data.
        await page.goto(`/trazas?call=${bookingCall}`);
      }
      if (screen.route === "/evaluacion") {
        await expect(page.getByText("Tasa de éxito")).toBeVisible();
        await expect(page.locator("tbody tr").first()).toBeVisible();
        await expect(page.getByText("Modelo demo · determinista")).toBeVisible();
      }
      if (screen.route === "/auditoria") {
        await expect(page.getByText(/Cadena íntegra/).first()).toBeVisible();
      }
      if (screen.route === "/ajustes") {
        await expect(page.getByText("Proveedor")).toBeVisible();
        await expect(page.getByText("Políticas").first()).toBeVisible();
        await expect(page.getByText("Acerca de")).toBeVisible();
      }
      if (screen.route === "/trazas") {
        await expect(page.getByText("Voz", { exact: true })).toBeVisible();
        await expect(page.getByText("Grafo", { exact: true })).toBeVisible();
      }
      if (screen.route === "/agenda") {
        await expect(page.getByText("Lun", { exact: true }).first()).toBeVisible();
      }
      await assertScreen(page, screen.name);
      await shoot(page, screen.route.slice(1), theme);
    }
  }
});

test.describe("booking demo video", () => {
  test("@capture records the scripted booking scenario for the demo GIF", async ({ page }) => {
    test.setTimeout(200_000);
    await page.goto("/simulador");
    const card = page.locator("li", { hasText: "Agendar una limpieza" });
    await card.getByRole("button", { name: "Reproducir escenario" }).click();
    await expect(page.getByText(/dos turnos disponibles/)).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText(/Con gusto\. Que tenga un buen día\./)).toBeVisible({
      timeout: 120_000,
    });
    await page.waitForTimeout(2000);
  });
});
