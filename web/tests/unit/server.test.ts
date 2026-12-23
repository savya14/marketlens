import { afterEach, describe, expect, it, vi } from "vitest";

import { getRevenues } from "@/lib/api/server";

import { metricValue } from "./values";

/** An API with these companies. JPM has no revenue, and `broken` is a company whose group fails. */
function api(tickers: string[], broken?: string) {
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (address: URL) => {
    if (address.pathname === "/v1/companies") {
      return Response.json({ companies: tickers.map((ticker) => ({ ticker })) });
    }
    const group = address.searchParams.get("tickers")!.split(",");
    asked.push(address.search);
    if (broken && group.includes(broken)) return Response.json({ detail: "x" }, { status: 503 });
    return Response.json({
      series: group.map((ticker) => ({
        ticker,
        values: ticker === "JPM" ? [] : [metricValue({ value: `${ticker.length}` })],
      })),
    });
  });
  return asked;
}

describe("the revenues of the first page", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("come from the same few comparisons for everybody", async () => {
    const asked = api(["AAPL", "BRK-B", "COST", "DE", "GE", "JPM", "NVDA"]);

    const revenues = await getRevenues();

    expect(asked).toHaveLength(2);
    expect(asked[0]).toContain("tickers=AAPL%2CBRK-B%2CCOST%2CDE%2CGE");
    expect(Object.keys(revenues ?? {})).toEqual(["AAPL", "BRK-B", "COST", "DE", "GE", "NVDA"]);
    expect(revenues?.["BRK-B"]?.value).toBe("5");
  });

  it("are left out as a whole when a part of them is missing", async () => {
    api(["AAPL", "BRK-B", "COST", "DE", "GE", "JPM", "NVDA"], "NVDA");

    expect(await getRevenues()).toBeUndefined();
  });
});
