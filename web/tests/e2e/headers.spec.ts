import { expect, test } from "@playwright/test";

test("every kind of answer carries the security headers", async ({ request }) => {
  // A page, the API, an answer of Caddy's own, and a page that does not exist.
  for (const path of ["/", "/v1/companies", "/v1/admin/jobs", "/no-such-page"]) {
    const headers = (await request.get(path)).headers();
    expect(headers["content-security-policy"], path).toContain("frame-ancestors 'none'");
    expect(headers["strict-transport-security"], path).toMatch(/^max-age=\d+$/);
    expect(headers["x-content-type-options"], path).toBe("nosniff");
    expect(headers["referrer-policy"], path).toBe("strict-origin-when-cross-origin");
    expect(headers["permissions-policy"], path).toContain("camera=()");
    expect(headers["server"], path).toBeUndefined();
    // Only a staging site asks search engines to stay away.
    expect(headers["x-robots-tag"], path).toBeUndefined();
  }
});

test("the content security policy blocks nothing the pages need", async ({ page }) => {
  const blocked: string[] = [];
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) blocked.push(message.text());
  });
  for (const path of ["/", "/compare"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
  }
  expect(blocked).toEqual([]);
});
