import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

const UI_ROOT = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(UI_ROOT, "..");

export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [
    ["list"],
    ["html", { outputFolder: "playwright-report", open: "never" }],
  ],
  outputDir: "test-results",
  snapshotPathTemplate: "{testDir}/__screenshots__/{arg}{ext}",
  use: {
    baseURL: "http://127.0.0.1:22002",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [
    {
      name: "chromium",
      testIgnore: /layout\.spec\.ts/,
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
        deviceScaleFactor: 2,
        permissions: ["microphone"],
        launchOptions: {
          args: ["--autoplay-policy=no-user-gesture-required"],
        },
      },
    },
    {
      name: "chromium-1280",
      testMatch: /layout\.spec\.ts/,
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 800 },
        deviceScaleFactor: 1,
        permissions: ["microphone"],
      },
    },
  ],
  webServer: {
    command:
      "rm -rf ui/e2e/.tmp-home && uv run clinic-voice serve --demo --port 22002 --no-open",
    cwd: REPO_ROOT,
    url: "http://127.0.0.1:22002/api/v1/health",
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      CLINIC_HOME: path.join(UI_ROOT, "e2e", ".tmp-home"),
      PYTHONUNBUFFERED: "1",
    },
  },
});
