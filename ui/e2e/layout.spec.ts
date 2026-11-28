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

test("the §10 top bar keeps its three regions apart at 1280x800", async ({ page }) => {
  await page.goto("/llamadas");
  await expect(page.getByRole("banner")).toBeVisible();
  const boxes = await page.evaluate(() => {
    const header = document.querySelector("header");
    if (!header) return null;
    const left = header.firstElementChild as HTMLElement | null;
    const center = header.querySelector<HTMLElement>('button[aria-label="Abrir la paleta de comandos"]');
    const right = header.lastElementChild as HTMLElement | null;
    if (!left || !center || !right) return null;
    return {
      leftRight: left.getBoundingClientRect().right,
      centerLeft: center.getBoundingClientRect().left,
      centerRight: center.getBoundingClientRect().right,
      rightLeft: right.getBoundingClientRect().left,
      centerWidth: center.getBoundingClientRect().width,
    };
  });
  expect(boxes).not.toBeNull();
  expect(boxes!.centerLeft).toBeGreaterThanOrEqual(boxes!.leftRight);
  expect(boxes!.centerRight).toBeLessThanOrEqual(boxes!.rightLeft);
  expect(boxes!.centerWidth).toBeLessThanOrEqual(420);
});

test("DESIGN layout rules hold on every route at 1280x800", async ({ page }) => {
  test.setTimeout(180_000);
  const failures: string[] = [];

  for (const route of ROUTES) {
    await page.goto(route);
    await expect(page.locator("main h1").first()).toBeVisible();
    await page.waitForTimeout(300);

    const horizontal = await page.evaluate(() => ({
      width: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      body: document.body.scrollWidth,
    }));
    if (horizontal.document > horizontal.width + 1 || horizontal.body > horizontal.width + 1) {
      failures.push(`${route}: horizontal scroll ${JSON.stringify(horizontal)}`);
    }

    const primary = await page.evaluate(() => {
      const isVisible = (element: Element): boolean => {
        const rect = element.getBoundingClientRect();
        const style = window.getComputedStyle(element);
        return rect.width > 0 && rect.height > 0 && style.visibility !== "hidden";
      };
      const regions = new WeakMap<Element, number>();
      let next = 0;
      const grouped = new Map<number, string[]>();
      const buttons = [
        ...document.querySelectorAll<HTMLElement>('main button[data-variant="primary"]'),
      ].filter(isVisible);
      for (const button of buttons) {
        const region =
          button.closest('[role="group"], [role="dialog"], section, aside') ??
          document.querySelector("main");
        if (!region) continue;
        let id = regions.get(region);
        if (id === undefined) {
          id = next++;
          regions.set(region, id);
        }
        const label = button.getAttribute("aria-label") ?? button.textContent?.trim() ?? "primary";
        grouped.set(id, [...(grouped.get(id) ?? []), label]);
      }
      return [...grouped.values()].filter((labels) => labels.length > 1);
    });
    if (primary.length > 0) {
      failures.push(`${route}: multiple primary buttons per region ${JSON.stringify(primary)}`);
    }

    const crowded = await page.evaluate(() => {
      const isVisible = (element: Element): boolean => {
        const rect = element.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0;
      };
      const violations: string[] = [];
      for (const container of document.querySelectorAll<HTMLElement>("main div, main header, main section")) {
        if (!isVisible(container)) continue;
        const style = window.getComputedStyle(container);
        if (style.display !== "flex" || !style.flexDirection.startsWith("row")) continue;
        const buttons = [...container.children].filter(
          (child) =>
            child instanceof HTMLElement &&
            child.tagName === "BUTTON" &&
            child.hasAttribute("data-variant") &&
            isVisible(child),
        );
        if (buttons.length > 3) {
          violations.push(
            `${container.tagName}.${container.className.toString().slice(0, 60)} -> ${buttons
              .map((button) => button.textContent?.trim() || button.getAttribute("aria-label"))
              .join(" | ")}`,
          );
        }
      }
      return violations;
    });
    if (crowded.length > 0) {
      failures.push(`${route}: more than 3 action buttons in a row ${JSON.stringify(crowded)}`);
    }

    const paneHeaders = await page.evaluate(() => {
      const violations: string[] = [];
      for (const pane of document.querySelectorAll<HTMLElement>("[data-pane]")) {
        const header = pane.querySelector("header");
        const height = header?.getBoundingClientRect().height ?? 0;
        if (!header || height < 48 || height > 64) {
          violations.push(`${pane.dataset.pane ?? pane.tagName} header height ${height}`);
        }
      }
      return violations;
    });
    if (paneHeaders.length > 0) {
      failures.push(`${route}: pane headers ${JSON.stringify(paneHeaders)}`);
    }

    const iconButtons = page.locator('main button[data-variant]:visible');
    const count = await iconButtons.count();
    let firstIconButton: import("@playwright/test").Locator | null = null;
    for (let index = 0; index < count; index += 1) {
      const button = iconButtons.nth(index);
      const text = ((await button.textContent()) ?? "").trim();
      if (text.length > 0) continue;
      const label = await button.getAttribute("aria-label");
      const state = await button.getAttribute("data-state");
      if (!label) failures.push(`${route}: icon-only button without aria-label`);
      if (state === null) failures.push(`${route}: icon-only button without tooltip trigger`);
      if (!firstIconButton && !(await button.isDisabled())) firstIconButton = button;
    }
    if (firstIconButton) {
      await firstIconButton.focus();
      await expect(page.getByRole("tooltip")).toBeVisible({ timeout: 3000 });
      await page.keyboard.press("Escape");
    }

    const truncated = await page.evaluate(() => {
      const violations: string[] = [];
      for (const element of document.querySelectorAll<HTMLElement>("main *")) {
        const style = window.getComputedStyle(element);
        if (style.textOverflow !== "ellipsis") continue;
        if (element.scrollWidth <= element.clientWidth + 1) continue;
        const text = element.textContent?.trim() ?? "";
        if (!text) continue;
        const hasTitle = Boolean(
          element.title ||
            element.closest("[title]") ||
            element.closest("button[data-state]"),
        );
        if (!hasTitle) violations.push(`${element.tagName}.${element.className.toString().slice(0, 50)} -> ${text.slice(0, 40)}`);
      }
      return violations;
    });
    if (truncated.length > 0) {
      failures.push(`${route}: truncated text without tooltip ${JSON.stringify(truncated)}`);
    }
  }

  expect(failures, failures.join("\n")).toEqual([]);
});
