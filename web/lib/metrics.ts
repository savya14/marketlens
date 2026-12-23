import type { Schemas } from "@/lib/api/client";

type Metric = Schemas["MetricSeries"];

/** What stands together in the table of all metrics, in the order of a report. */
const GROUPS: [name: string, metrics: string[]][] = [
  [
    "Income",
    ["revenue", "cost_of_revenue", "gross_profit", "rnd_expense", "operating_income", "net_income"],
  ],
  ["Cash flow", ["operating_cash_flow", "capex", "dividends_paid"]],
  [
    "Balance sheet",
    ["total_assets", "cash", "total_liabilities", "long_term_debt", "shareholders_equity"],
  ],
  ["Per share", ["eps_diluted", "dividends_per_share", "diluted_shares", "shares_outstanding"]],
];

export type MetricGroup = { name: string; metrics: Metric[] };

/** The metrics in their groups. One that no group knows is not lost: it comes last. */
export function groupMetrics(metrics: Metric[]): MetricGroup[] {
  const known = new Set(GROUPS.flatMap(([, names]) => names));
  const groups = GROUPS.map(([name, names]) => ({
    name,
    metrics: names.flatMap((wanted) => metrics.filter(({ metric }) => metric === wanted)),
  }));
  groups.push({ name: "Other", metrics: metrics.filter(({ metric }) => !known.has(metric)) });
  return groups.filter((group) => group.metrics.length > 0);
}

/** The metric that an address asks for; the first one, revenue, if it asks for none that we have. */
export function chosenMetric(metrics: Metric[], asked: string | string[] | undefined): Metric | undefined {
  return metrics.find(({ metric }) => metric === asked) ?? metrics[0];
}
