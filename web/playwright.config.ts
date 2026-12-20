import { defineConfig } from "@playwright/test";

/** Runs against a stack that is already up, through Caddy: `make site-up`. */
export default defineConfig({
  testDir: "tests/e2e",
  forbidOnly: !!process.env.CI,
  reporter: "list",
  use: {
    baseURL: process.env.SITE_URL ?? "http://localhost:8080",
    trace: "retain-on-failure",
  },
});
