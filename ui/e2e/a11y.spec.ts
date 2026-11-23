import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";

test.use({ storageState: "e2e/.auth/recepcion.json" });

const ROUTES = [
  "/llamadas",
  "/simulador",
  "/aprobaciones",
  "/agenda",
  "/auditoria",
  "/trazas",
  "/evaluacion",
  "/ajustes",
] as const;

async function expectNoSeriousViolations(page: import("@playwright/test").Page): Promise<void> {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  const blocking = results.violations.filter(
    (violation) => violation.impact === "serious" || violation.impact === "critical",
  );
  const summary = blocking
    .map(
      (violation) =>
        `${violation.id} (${violation.impact}): ${violation.help} -> ${violation.nodes
          .map((node) => node.target.join(" "))
          .join(", ")}`,
    )
    .join("\n");
  expect(blocking, summary).toEqual([]);
}

test("login has no serious accessibility violations in light and dark", async ({ page }) => {
  for (const theme of ["light", "dark"] as const) {
    await page.goto("/login");
    await page.evaluate((value) => window.localStorage.setItem("clinic-theme", value), theme);
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expectNoSeriousViolations(page);
  }
});

test("every operator route is accessible in light and dark", async ({ page }) => {
  test.setTimeout(180_000);
  for (const theme of ["light", "dark"] as const) {
    await page.goto("/llamadas");
    await page.evaluate((value) => window.localStorage.setItem("clinic-theme", value), theme);
    for (const route of ROUTES) {
      await page.goto(route);
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.locator("main header h1, main h1").first()).toBeVisible();
      await page.waitForTimeout(400);
      await expectNoSeriousViolations(page);
    }
  }
});
