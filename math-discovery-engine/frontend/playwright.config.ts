import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end smoke tests: the real backend and the production build of the web app, driven in a browser.
 *
 *   npm run build && npm run test:e2e
 *
 * Both servers are started here unless they are already running (outside CI). The backend runs from the
 * uv workspace (`uv sync` first); the web app is the standalone build, served by e2e/serve.mjs. PW_CHANNEL picks an installed browser instead of Playwright's own
 * Chromium, e.g. PW_CHANNEL=msedge on Windows.
 */
const API_PORT = 8000;
const WEB_PORT = 3000;
const CI = !!process.env.CI;

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  expect: { timeout: 60_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, channel: process.env.PW_CHANNEL },
    },
  ],
  webServer: [
    {
      command: `uv run --no-sync --directory ../backend uvicorn mde.app:app --host 127.0.0.1 --port ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: !CI,
      timeout: 120_000,
      // Every domain is computed in a row; the rate limit is for the open internet, not this test.
      env: { MDE_RATE_LIMIT_PER_MINUTE: "0" },
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      command: `node e2e/serve.mjs ${WEB_PORT}`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: !CI,
      timeout: 120_000,
    },
  ],
});
