import { PHASE_DEVELOPMENT_SERVER, PHASE_PRODUCTION_BUILD } from "next/constants";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { browserGet, explain } from "@/lib/api/browser";
import { ApiError, requestPath } from "@/lib/api/client";
import { apiGet, getFiling, knownTicker, ONE_DAY, orNotFound } from "@/lib/api/server";
import nextConfig from "@/next.config";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("API_BASE_URL", "http://api:8000");
});

function requestedUrl(): string {
  return String(fetchMock.mock.calls[0]?.[0]);
}

describe("requestPath", () => {
  it("fills in the path and escapes what goes into it", () => {
    const route = "/v1/filings/{accession}/sections/{item}";
    const query = { offset: 20_000 };

    expect(requestPath(route, { path: { accession: "0-1", item: "I.2" }, query })).toBe(
      "/v1/filings/0-1/sections/I.2?offset=20000",
    );
    expect(requestPath(route, { path: { accession: "a/b", item: "?x=é" } })).toBe(
      "/v1/filings/a%2Fb/sections/%3Fx%3D%C3%A9",
    );
  });

  it("escapes query values and leaves out the missing ones", () => {
    const query = { query: "a&b=c", cursor: null, limit: undefined };

    expect(requestPath("/v1/companies", { query })).toBe("/v1/companies?query=a%26b%3Dc");
    expect(requestPath("/v1/companies", {})).toBe("/v1/companies");
  });
});

describe("apiGet", () => {
  it("returns the body, and asks for it to be cached for five minutes", async () => {
    const page = { companies: [], next_cursor: null };
    fetchMock.mockResolvedValue(Response.json(page));

    expect(await apiGet("/v1/companies", { query: { limit: 200 } })).toEqual(page);
    expect(requestedUrl()).toBe("http://api:8000/v1/companies?limit=200");
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ next: { revalidate: 300 } });
  });

  it("can keep an answer for a day", async () => {
    fetchMock.mockResolvedValue(Response.json({}));

    await apiGet("/v1/companies", {}, ONE_DAY);

    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ next: { revalidate: 86_400 } });
  });

  it("uses the local API when API_BASE_URL is not set", async () => {
    vi.stubEnv("API_BASE_URL", undefined);
    fetchMock.mockResolvedValue(Response.json({}));

    await apiGet("/v1/companies", {});

    expect(requestedUrl()).toBe("http://localhost:8000/v1/companies");
  });

  it("throws what the problem JSON says", async () => {
    const problem = { title: "Too many requests", status: 429, detail: "slow down", request_id: "r1" };
    const headers = { "Retry-After": "7" };
    fetchMock.mockResolvedValue(Response.json(problem, { status: 429, headers }));

    const error = await apiGet("/v1/companies", {}).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, requestId: "r1", retryAfter: 7 });
    expect(String(error)).toContain("slow down");
  });

  it("throws an ApiError when the error is not JSON either", async () => {
    fetchMock.mockResolvedValue(
      new Response("<html>", { status: 502, statusText: "Bad Gateway" }),
    );

    await expect(apiGet("/v1/companies", {})).rejects.toMatchObject({
      status: 502,
      requestId: null,
      retryAfter: null,
      message: "API 502: Bad Gateway (request unknown)",
    });
  });
});

// `notFound()` throws an error that Next turns into the not-found page with a 404.
const NOT_FOUND = /NEXT_HTTP_ERROR_FALLBACK;404/;

describe("what is not there", () => {
  it("is the not-found page for a 404 of the API, and an error for anything else", async () => {
    const missing = new ApiError(404, "no filing", null);
    const broken = new ApiError(500, "down", null);

    await expect(orNotFound(Promise.reject(missing))).rejects.toThrow(NOT_FOUND);
    await expect(orNotFound(Promise.reject(broken))).rejects.toBe(broken);
    expect(await orNotFound(Promise.resolve(1))).toBe(1);
  });

  it("never asks the API about something that cannot be an accession number", async () => {
    for (const accession of ["..", "0000320193-25-00007", "0000320193-25-000079x", ""]) {
      await expect(async () => getFiling(accession)).rejects.toThrow(NOT_FOUND);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("looks a ticker up in the list of companies, in any case", async () => {
    fetchMock.mockImplementation(async () =>
      Response.json({ companies: [{ ticker: "BRK-B" }], next_cursor: null }),
    );

    expect(await knownTicker("brk-b")).toBe("BRK-B");
    await expect(knownTicker("ZZZZ")).rejects.toThrow(NOT_FOUND);
    for (const [url] of fetchMock.mock.calls) expect(String(url)).not.toContain("ZZZZ");
  });
});

describe("browserGet", () => {
  it("asks the page's own origin", async () => {
    fetchMock.mockResolvedValue(Response.json({}));

    await browserGet("/v1/financials/compare", { query: { tickers: "A,B", metric: "revenue" } });

    expect(requestedUrl()).toBe("/v1/financials/compare?tickers=A%2CB&metric=revenue");
  });

  it("tells a visitor over the limit how long to wait, and no internals otherwise", () => {
    expect(explain(new ApiError(429, "x", null, 12))).toContain("Try again in 12 s");
    expect(explain(new ApiError(429, "x", null))).toContain("Try again in a moment");
    expect(explain(new ApiError(500, "secret", "r1"))).not.toContain("secret");
    expect(explain(new TypeError("failed to fetch"))).toContain("Try again");
  });
});

describe("next.config", () => {
  it("forwards /v1 to the API in development and never in a build", async () => {
    const development = nextConfig(PHASE_DEVELOPMENT_SERVER);

    expect(await development.rewrites?.()).toEqual([
      { source: "/v1/:path*", destination: "http://api:8000/v1/:path*" },
    ]);
    expect(nextConfig(PHASE_PRODUCTION_BUILD).rewrites).toBeUndefined();
  });
});

/** Never called: `npm run typecheck` fails if one of these stops being a type error. */
export function rejectedByTheCompiler() {
  // @ts-expect-error the admin routes are not for the web app
  void apiGet("/v1/admin/jobs", {});
  // @ts-expect-error not a parameter of this route
  void apiGet("/v1/companies", { query: { ticker: "AAPL" } });
  // @ts-expect-error not a route
  void apiGet("/v1/nothing", {});
  // @ts-expect-error the path needs a ticker
  void apiGet("/v1/companies/{ticker}", {});
  // @ts-expect-error a comparison needs a metric
  void browserGet("/v1/financials/compare", { query: { tickers: "A" } });
}
