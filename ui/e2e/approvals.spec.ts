import { expect, test } from "./fixtures";
import {
  API_URL,
  startScenario,
  waitForPendingApproval,
} from "./support/demoServer";

test.use({ storageState: "e2e/.auth/recepcion.json" });

test("requires a reject reason and approves a pending cancellation", async ({
  page,
  apiAs,
}) => {
  test.setTimeout(180_000);
  const api = await apiAs("recepcion");
  const callId = await startScenario(api, "cancelar-menos-24h");
  const approval = await waitForPendingApproval(api);
  const approvalId = String(approval.id);

  await page.goto("/aprobaciones");
  await expect(page.getByRole("heading", { name: "Aprobaciones" })).toBeVisible();
  const card = page.locator("li").filter({ hasText: "Cancelar" }).first();
  await expect(card).toBeVisible();

  await card.getByRole("button", { name: "Rechazar" }).click();
  const dialog = page.getByRole("dialog", { name: "Rechazar la solicitud" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Rechazar solicitud" }).click();
  await expect(dialog.getByText("El motivo es obligatorio.")).toBeVisible();
  await dialog.getByRole("button", { name: "Cancelar" }).click();
  await expect(dialog).toBeHidden();

  await card.getByRole("button", { name: "Aprobar" }).click();
  await expect(page.getByText("Solicitud aprobada.").first()).toBeVisible();
  await expect(card).toBeHidden();

  await expect
    .poll(
      async () => {
        const response = await api.get(`${API_URL}/calls/${callId}`);
        if (!response.ok()) return "";
        const detail = (await response.json()) as {
          turns: Array<{ role: string; text: string }>;
        };
        return detail.turns
          .filter((turn) => turn.role === "agent")
          .map((turn) => turn.text)
          .join(" ");
      },
      { timeout: 30_000 },
    )
    .toMatch(/cancelad/i);

  const decision = await api.get(`${API_URL}/approvals?status=approved`);
  expect(decision.ok()).toBeTruthy();
  const rows = (await decision.json()) as Array<{ id: string }>;
  expect(rows.some((row) => row.id === approvalId)).toBeTruthy();
});
