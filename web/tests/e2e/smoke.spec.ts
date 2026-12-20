import { expect, test } from "@playwright/test";

test("one origin serves the site and the API, and never the admin routes", async ({
  page,
  request,
}) => {
  const api = await request.get("/v1/companies?limit=200");
  expect(api.status()).toBe(200);
  const { companies } = await api.json();
  expect(companies.length).toBeGreaterThan(0);

  const response = await page.goto("/");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("heading", { name: "MarketLens" })).toBeVisible();
  // One row per company the API has, plus the header.
  await expect(page.getByRole("row")).toHaveCount(companies.length + 1);
  await expect(page.getByRole("cell", { name: "NVDA", exact: true })).toBeVisible();

  expect((await request.get("/health")).status()).toBe(200);

  // The API itself answers 401 or 503 here, so a 404 is Caddy's.
  expect((await request.get("/v1/admin/jobs")).status()).toBe(404);
});
