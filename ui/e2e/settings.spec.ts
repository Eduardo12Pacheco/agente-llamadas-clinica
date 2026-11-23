import { execFileSync } from "node:child_process";
import { expect, test } from "./fixtures";
import { HOME_DIR } from "./support/demoServer";

const SECRETS_PATH = `${HOME_DIR}/secrets.json`;
const TEST_KEY = "sk-e2e-write-only-never-echo-1234567890";

function removeOpenAiSecret(): void {
  execFileSync(
    "python3",
    [
      "-I",
      "-c",
      "import json, sys, pathlib; p = pathlib.Path(sys.argv[1]); data = json.loads(p.read_text()) if p.exists() else {}; data.pop('openai_api_key', None); p.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False)); p.chmod(0o600)",
      SECRETS_PATH,
    ],
    { encoding: "utf8" },
  );
}

test.describe("Ajustes as admin", () => {
  test.use({ storageState: "e2e/.auth/admin.json" });

  test("edits the STT model, keeps the key write-only and shows the policy table", async ({
    page,
  }) => {
    try {
      await page.goto("/ajustes");
      await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
      await expect(page.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio.")).toBeVisible();

      const sttSelect = page.getByRole("combobox", { name: "Modelo de reconocimiento" });
      await sttSelect.click();
      await page.getByRole("option", { name: /^base/ }).click();
      await page.getByRole("button", { name: "Guardar cambios" }).click();
      await expect(page.getByText("Configuración guardada.").first()).toBeVisible();

      await sttSelect.click();
      await page.getByRole("option", { name: /^small/ }).click();
      await page.getByRole("button", { name: "Guardar cambios" }).click();
      await expect(page.getByText("Configuración guardada.").first()).toBeVisible();

      const keyInput = page.getByLabel("Clave de OpenAI");
      await expect(keyInput).toHaveAttribute("type", "password");
      await keyInput.fill(TEST_KEY);
      await page.getByRole("button", { name: "Guardar", exact: true }).click();
      await expect(page.getByText("Configuración guardada.").first()).toBeVisible();
      await page.reload();
      await expect(page.getByText("Configurada", { exact: true })).toBeVisible();
      await expect(page.locator("body")).not.toContainText(TEST_KEY);
      await expect(page.getByLabel("Clave de OpenAI")).toHaveValue("");

      await expect(page.getByText("book_appointment")).toBeVisible();
      await expect(page.getByText("cancel_appointment")).toBeVisible();
    } finally {
      removeOpenAiSecret();
    }
  });
});

test.describe("Ajustes as recepcion", () => {
  test.use({ storageState: "e2e/.auth/recepcion.json" });

  test("is read-only for non-admin roles", async ({ page }) => {
    await page.goto("/ajustes");
    await expect(page.getByRole("heading", { name: "Ajustes" })).toBeVisible();
    await expect(page.getByText("Solo un administrador puede modificar la configuración.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Guardar cambios" })).toBeDisabled();
    await expect(page.getByRole("combobox", { name: "Modelo de reconocimiento" })).toBeDisabled();
    await expect(page.getByLabel("Clave de OpenAI")).toBeDisabled();
    await expect(page.getByText("Solo un administrador puede eliminar datos.")).toBeVisible();
  });
});
