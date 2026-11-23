/** Shared paths and small helpers for the Playwright suite (T20). */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { APIRequestContext } from "@playwright/test";

export type Role = "recepcion" | "clinician" | "admin";

export const BASE_URL = "http://127.0.0.1:22002";
export const API_URL = `${BASE_URL}/api/v1`;

const here = path.dirname(fileURLToPath(import.meta.url));
export const UI_ROOT = path.resolve(here, "../..");
export const REPO_ROOT = path.resolve(UI_ROOT, "..");
export const E2E_ROOT = path.join(UI_ROOT, "e2e");
export const HOME_DIR = path.join(E2E_ROOT, ".tmp-home");
export const AUTH_DIR = path.join(E2E_ROOT, ".auth");
export const SCREENSHOT_DIR = path.join(REPO_ROOT, "docs", "assets", "screenshots");
export const AUDIO_FIXTURE = path.join(
  REPO_ROOT,
  "tests",
  "fixtures",
  "audio",
  "hola_ceibo.wav",
);
export const DATABASE_PATH = path.join(HOME_DIR, "clinic.db");
export const CREDENTIALS_PATH = path.join(HOME_DIR, "demo-credentials.json");

export function authStatePath(role: Role): string {
  return path.join(AUTH_DIR, `${role}.json`);
}

export async function readCredentials(): Promise<Record<Role, string>> {
  const raw = await readFile(CREDENTIALS_PATH, "utf8");
  const parsed = JSON.parse(raw) as Record<string, unknown>;
  const roles: Role[] = ["recepcion", "clinician", "admin"];
  const credentials = {} as Record<Role, string>;
  for (const role of roles) {
    const value = parsed[role];
    if (typeof value !== "string" || value.length === 0) {
      throw new Error(`demo credentials do not contain a password for ${role}`);
    }
    credentials[role] = value;
  }
  return credentials;
}

/** Read the CSRF token that the API binds to the current session cookie. */
export async function csrfToken(api: APIRequestContext): Promise<string> {
  const response = await api.get(`${API_URL}/auth/me`);
  if (!response.ok()) {
    throw new Error(`auth/me failed with ${response.status()}`);
  }
  const body = (await response.json()) as { csrf_token?: unknown };
  if (typeof body.csrf_token !== "string") {
    throw new Error("auth/me did not return a CSRF token");
  }
  return body.csrf_token;
}

export async function writeJson(
  api: APIRequestContext,
  pathName: string,
  data?: unknown,
): Promise<import("@playwright/test").APIResponse> {
  const csrf = await csrfToken(api);
  return api.post(`${API_URL}${pathName}`, {
    data: data ?? {},
    headers: { "X-CSRF-Token": csrf },
  });
}

export async function startScenario(
  api: APIRequestContext,
  scenarioId: string,
): Promise<string> {
  const response = await writeJson(api, `/sim/scenarios/${scenarioId}/play`);
  if (!response.ok()) {
    throw new Error(`scenario ${scenarioId} failed with ${response.status()}`);
  }
  const body = (await response.json()) as { call_id?: unknown };
  if (typeof body.call_id !== "string") {
    throw new Error(`scenario ${scenarioId} returned no call_id`);
  }
  return body.call_id;
}

export async function waitForCallEnded(
  api: APIRequestContext,
  callId: string,
  timeoutMs = 45_000,
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const response = await api.get(`${API_URL}/calls/${callId}`);
    if (response.ok()) {
      const body = (await response.json()) as { status?: unknown };
      if (body.status !== "active") return;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`call ${callId} did not end in time`);
}

export async function waitForPendingApproval(
  api: APIRequestContext,
  timeoutMs = 120_000,
): Promise<Record<string, unknown>> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const response = await api.get(`${API_URL}/approvals?status=pending`);
    if (response.ok()) {
      const rows = (await response.json()) as Array<Record<string, unknown>>;
      const first = rows[0];
      if (first) return first;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("no pending approval appeared in time");
}
