import { defineConfig } from "@playwright/test";

/**
 * The public site as `npm run build:showcase` leaves it, behind a server that answers like GitHub Pages. It needs no
 * API. With SITE_URL the same tests look at a site that is up already; the address ends with a slash.
 */
const PORT = 8097;

export default defineConfig({
  testDir: "tests/showcase",
  outputDir: "showcase/test-results", // not the folder of the app's tests, which can run at the same time
  forbidOnly: !!process.env.CI,
  reporter: "list",
  use: {
    baseURL: process.env.SITE_URL ?? `http://localhost:${PORT}/marketlens/`,
    trace: "retain-on-failure",
  },
  webServer: process.env.SITE_URL
    ? undefined
    : { command: `node tests/showcase/serve.mjs showcase/out ${PORT}`, port: PORT, reuseExistingServer: false },
});
