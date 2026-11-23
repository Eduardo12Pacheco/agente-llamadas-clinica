import { expect, test } from "./fixtures";

test.describe("login", () => {
  test("rejects a wrong password and signs a demo operator in", async ({
    page,
    credentials,
  }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Ingresar a la consola" })).toBeVisible();
    await expect(
      page.getByText("Clínica ficticia con datos sintéticos — demostración de portafolio."),
    ).toBeVisible();

    await page.getByLabel("Usuario").fill("recepcion");
    await page.getByLabel("Contraseña").fill("not-the-password");
    await page.getByRole("button", { name: "Ingresar" }).click();
    await expect(page.getByRole("alert")).toHaveText("Usuario o contraseña incorrectos.");

    await page.getByLabel("Contraseña").fill(credentials.recepcion);
    await page.getByRole("button", { name: "Ingresar" }).click();
    await expect(page).toHaveURL(/\/llamadas$/);
    await expect(page.getByRole("heading", { name: "Llamadas" })).toBeVisible();
    await expect(page.getByText("Demo", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Menú de usuario" }).click();
    await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
    await expect(page).toHaveURL(/\/login$/);
  });

  test("each seeded role can sign in", async ({ page, credentials }) => {
    for (const role of ["recepcion", "clinician", "admin"] as const) {
      await page.goto("/login");
      await page.getByLabel("Usuario").fill(role);
      await page.getByLabel("Contraseña").fill(credentials[role]);
      await page.getByRole("button", { name: "Ingresar" }).click();
      await expect(page).toHaveURL(/\/llamadas$/);
      await page.getByRole("button", { name: "Menú de usuario" }).click();
      await expect(page.getByText(`${role} · ${role}`)).toBeVisible();
      await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
      await expect(page).toHaveURL(/\/login$/);
    }
  });
});
