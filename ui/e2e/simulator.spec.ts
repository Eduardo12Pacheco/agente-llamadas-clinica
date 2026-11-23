import { expect, test } from "./fixtures";
import { AUDIO_FIXTURE } from "./support/demoServer";
import { installMicStub, routeAudioFixture } from "./support/micStub";

test.use({ storageState: "e2e/.auth/recepcion.json" });

test.describe("Simulador", () => {
  test("runs a stubbed microphone call through the browser pipeline", async ({ page }) => {
    await routeAudioFixture(page, AUDIO_FIXTURE);
    await installMicStub(page);
    await page.goto("/simulador");

    await expect(page.getByRole("heading", { name: "Simulador de llamada" })).toBeVisible();
    await expect(page.getByText("Escenarios", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Iniciar llamada" }).click();

    await expect(page.getByText("Escuchando", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Hola, quiero agendar una limpieza dental")).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.getByText(/dos turnos disponibles/)).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText(/1\.er audio \d+ ms/).first()).toBeVisible();

    await page.getByRole("button", { name: "Silenciar micrófono" }).click();
    await expect(page.getByText("Micrófono silenciado")).toBeVisible();
    await page.getByRole("button", { name: "Reactivar micrófono" }).click();

    await page.getByRole("button", { name: "Mostrar teclado" }).click();
    await page.getByRole("button", { name: "Tecla 2" }).click();
    await page.getByRole("button", { name: "Tecla 8" }).click();
    await page.getByRole("button", { name: "Tecla 0" }).click();

    await page.getByRole("button", { name: "Colgar" }).first().click();
    await expect(page.getByText("Llamada finalizada")).toBeVisible();
  });

  test("autoplays a scripted scenario and shows the operator panel", async ({ page }) => {
    await page.goto("/simulador");
    const card = page.locator("li", { hasText: "Precios y horarios" });
    await card.getByRole("button", { name: "Reproducir escenario" }).click();

    await expect(page.getByText(/Escenario en curso: Precios y horarios/).first()).toBeVisible();
    await expect(page.getByText(/La limpieza dental cuesta cuarenta dólares/)).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.getByText("Lo que ve el operador")).toBeVisible();
  });

  test("shows a banner when the microphone permission is denied", async ({
    page,
    context,
  }) => {
    await context.clearPermissions();
    await page.goto("/simulador");
    await page.getByRole("button", { name: "Iniciar llamada" }).click();
    await expect(page.getByText("No se pudo acceder al micrófono")).toBeVisible({
      timeout: 15_000,
    });
  });

  test("respects reduced motion for the call ring", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await routeAudioFixture(page, AUDIO_FIXTURE);
    await installMicStub(page);
    await page.goto("/simulador");
    await page.getByRole("button", { name: "Iniciar llamada" }).click();
    const ring = page.locator('[data-state="listening"]');
    await expect(ring).toHaveAttribute("data-reduced-motion", "true");
    await expect(page.getByText("Escuchando", { exact: true }).first()).toBeVisible();
  });
});
