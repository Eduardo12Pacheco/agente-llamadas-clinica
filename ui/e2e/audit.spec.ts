import { execFileSync } from "node:child_process";
import { expect, test } from "./fixtures";
import { DATABASE_PATH } from "./support/demoServer";

test.use({ storageState: "e2e/.auth/recepcion.json" });

const SEQUENCE = 1;

function readPayload(sequence: number): string {
  return execFileSync(
    "python3",
    [
      "-I",
      "-c",
      "import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); row = c.execute('select payload from audit_events where seq = ?', (int(sys.argv[2]),)).fetchone(); print(row[0] if row else '')",
      DATABASE_PATH,
      String(sequence),
    ],
    { encoding: "utf8" },
  ).trim();
}

function writePayload(sequence: number, payload: string): void {
  execFileSync(
    "python3",
    [
      "-I",
      "-c",
      "import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); c.execute('update audit_events set payload = ? where seq = ?', (sys.argv[2], int(sys.argv[3]))); c.commit(); c.close()",
      DATABASE_PATH,
      payload,
      String(sequence),
    ],
    { encoding: "utf8" },
  );
}

test("shows the chain as intact, detects tampering and restores it", async ({ page }) => {
  const original = readPayload(SEQUENCE);
  expect(original.length).toBeGreaterThan(0);

  await page.goto("/auditoria");
  await expect(page.getByRole("heading", { name: "Auditoría" })).toBeVisible();
  await expect(page.getByText(/Cadena íntegra/).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Exportar CSV" })).toBeVisible();

  const firstEvent = page.locator("tbody tr[tabindex='0']").first();
  await expect(firstEvent).toBeVisible();
  await firstEvent.click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("dialog").getByText("Hora", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");

  writePayload(SEQUENCE, "{}");
  try {
    await page.getByRole("button", { name: "Verificar de nuevo" }).click();
    await expect(page.getByText(/Cadena alterada en el evento #1/).first()).toBeVisible();
  } finally {
    writePayload(SEQUENCE, original);
  }
  await page.getByRole("button", { name: "Verificar de nuevo" }).click();
  await expect(page.getByText(/Cadena íntegra/).first()).toBeVisible();
});
