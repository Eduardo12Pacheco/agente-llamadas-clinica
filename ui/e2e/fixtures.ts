/** Test fixtures shared by every Playwright spec. */
import {
  test as base,
  expect,
  type APIRequestContext,
  type Page,
} from "@playwright/test";
import {
  BASE_URL,
  authStatePath,
  csrfToken,
  readCredentials,
  type Role,
} from "./support/demoServer";

export { expect };

interface Fixtures {
  credentials: Record<Role, string>;
  apiAs: (role: Role) => Promise<APIRequestContext>;
  loginAs: (role: Role) => Promise<void>;
  authenticatedPage: (role: Role) => Promise<Page>;
}

export const test = base.extend<Fixtures>({
  credentials: async ({}, use) => {
    await use(await readCredentials());
  },

  apiAs: async ({ playwright }, use) => {
    const contexts: APIRequestContext[] = [];
    const factory = async (role: Role): Promise<APIRequestContext> => {
      const context = await playwright.request.newContext({
        baseURL: BASE_URL,
        storageState: authStatePath(role),
      });
      contexts.push(context);
      return context;
    };
    await use(factory);
    for (const context of contexts) await context.dispose();
  },

  loginAs: async ({ page, credentials }, use) => {
    const login = async (role: Role): Promise<void> => {
      await page.goto("/login");
      await page.getByLabel("Usuario").fill(role);
      await page.getByLabel("Contraseña").fill(credentials[role]);
      await page.getByRole("button", { name: "Ingresar" }).click();
      await expect(page).toHaveURL(/\/llamadas/);
    };
    await use(login);
  },

  authenticatedPage: async ({ browser }, use) => {
    const contexts: Awaited<ReturnType<typeof browser.newContext>>[] = [];
    const factory = async (role: Role): Promise<Page> => {
      const context = await browser.newContext({
        baseURL: BASE_URL,
        storageState: authStatePath(role),
        viewport: { width: 1440, height: 900 },
        deviceScaleFactor: 2,
        permissions: ["microphone"],
      });
      contexts.push(context);
      const page = await context.newPage();
      return page;
    };
    await use(factory);
    for (const context of contexts) await context.close();
  },
});

export { csrfToken };
