import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against a live stack (web + API + seeded demo workspace):
 *   docker compose up   (or: API on :8000 and `npm run dev`)
 *   npm run test:e2e
 * Set E2E_BASE_URL to target another host, PW_CHANNEL=chrome to use an installed Chrome.
 */
const channel = process.env.PW_CHANNEL || undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000", trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel, viewport: { width: 1440, height: 900 } }, testIgnore: /mobile/ },
    { name: "mobile", use: { ...devices["Pixel 7"], channel }, testMatch: /mobile/ },
  ],
});
