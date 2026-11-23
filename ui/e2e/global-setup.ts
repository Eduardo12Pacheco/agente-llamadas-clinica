/** Playwright global setup: read the demo passwords and persist one session per role. */
import { mkdir } from "node:fs/promises";
import { request } from "@playwright/test";
import {
  API_URL,
  AUTH_DIR,
  BASE_URL,
  authStatePath,
  readCredentials,
  type Role,
} from "./support/demoServer";

const ROLES: Role[] = ["recepcion", "clinician", "admin"];

export default async function globalSetup(): Promise<void> {
  await mkdir(AUTH_DIR, { recursive: true });
  const credentials = await readCredentials();
  for (const role of ROLES) {
    const context = await request.newContext({ baseURL: BASE_URL });
    try {
      const response = await context.post(`${API_URL}/auth/login`, {
        data: { username: role, password: credentials[role] },
      });
      if (!response.ok()) {
        throw new Error(
          `demo login for ${role} failed with ${response.status()}: ${await response.text()}`,
        );
      }
      await context.storageState({ path: authStatePath(role) });
    } finally {
      await context.dispose();
    }
  }
}
