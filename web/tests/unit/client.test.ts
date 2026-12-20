import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet } from "@/lib/api/client";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("API_BASE_URL", "http://api:8000");
});

function requestedUrl(): string {
  return String(fetchMock.mock.calls[0]?.[0]);
}

describe("apiGet", () => {
  it("returns the body, and asks for it to be cached for five minutes", async () => {
    const page = { companies: [], next_cursor: null };
    fetchMock.mockResolvedValue(Response.json(page));

    expect(await apiGet("/v1/companies", { limit: 200 })).toEqual(page);
    expect(requestedUrl()).toBe("http://api:8000/v1/companies?limit=200");
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ next: { revalidate: 300 } });
  });

  it("escapes query values and leaves out the missing ones", async () => {
    fetchMock.mockResolvedValue(Response.json({}));

    await apiGet("/v1/companies", { query: "a&b=c", cursor: null, limit: undefined });

    expect(requestedUrl()).toBe("http://api:8000/v1/companies?query=a%26b%3Dc");
  });

  it("uses the local API when API_BASE_URL is not set", async () => {
    vi.stubEnv("API_BASE_URL", undefined);
    fetchMock.mockResolvedValue(Response.json({}));

    await apiGet("/v1/companies", {});

    expect(requestedUrl()).toBe("http://localhost:8000/v1/companies");
  });

  it("throws what the problem JSON says", async () => {
    const problem = { title: "Too many requests", status: 429, detail: "slow down", request_id: "r1" };
    fetchMock.mockResolvedValue(Response.json(problem, { status: 429 }));

    const error = await apiGet("/v1/companies", {}).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, requestId: "r1" });
    expect(String(error)).toContain("slow down");
  });

  it("throws an ApiError when the error is not JSON either", async () => {
    fetchMock.mockResolvedValue(
      new Response("<html>", { status: 502, statusText: "Bad Gateway" }),
    );

    await expect(apiGet("/v1/companies", {})).rejects.toMatchObject({
      status: 502,
      requestId: null,
      message: "API 502: Bad Gateway (request unknown)",
    });
  });
});

/** Never called: `npm run typecheck` fails if one of these stops being a type error. */
export function rejectedByTheCompiler() {
  // @ts-expect-error the admin routes are not for the web app
  void apiGet("/v1/admin/jobs", {});
  // @ts-expect-error not a parameter of this route
  void apiGet("/v1/companies", { ticker: "AAPL" });
  // @ts-expect-error not a route
  void apiGet("/v1/nothing", {});
}
