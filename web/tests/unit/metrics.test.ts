import { describe, expect, it } from "vitest";

import { chosenMetric, groupMetrics } from "@/lib/metrics";
import { toTsv } from "@/lib/tsv";

const series = (metric: string) => ({ metric, label: metric, unit: "USD", values: [] });

describe("the groups of metrics", () => {
  it("have a fixed order, whatever the API's is", () => {
    const groups = groupMetrics(["cash", "net_income", "eps_diluted", "revenue"].map(series));

    expect(groups.map(({ name, metrics }) => [name, metrics.map(({ metric }) => metric)])).toEqual([
      ["Income", ["revenue", "net_income"]],
      ["Balance sheet", ["cash"]],
      ["Per share", ["eps_diluted"]],
    ]);
  });

  it("do not lose a metric that is new", () => {
    const groups = groupMetrics([series("goodwill"), series("revenue")]);

    expect(groups.map(({ name }) => name)).toEqual(["Income", "Other"]);
  });
});

describe("the metric of an address", () => {
  const metrics = [series("revenue"), series("cash")];

  it("is the one it names, or the first", () => {
    expect(chosenMetric(metrics, "cash")?.metric).toBe("cash");
    expect(chosenMetric(metrics, "nothing")?.metric).toBe("revenue");
    expect(chosenMetric(metrics, undefined)?.metric).toBe("revenue");
    expect(chosenMetric([], "cash")).toBeUndefined();
  });
});

describe("a copied table", () => {
  it("has the values first, and then the source of each at the same place", () => {
    const text = toTsv(
      ["FY2026", "FY2025"],
      [{ label: "Revenue", unit: "USD", cells: [{ value: "215938000000", url: "https://a" }, null] }],
    );

    expect(text.split("\n").map((line) => line.split("\t"))).toEqual([
      ["Metric", "Unit", "FY2026", "FY2025"],
      ["Revenue", "USD", "215938000000", ""],
      [""],
      ["Source on sec.gov", "Unit", "FY2026", "FY2025"],
      ["Revenue", "USD", "https://a", ""],
    ]);
  });
});
