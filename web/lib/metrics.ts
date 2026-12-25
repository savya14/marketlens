import type { Schemas } from "@/lib/api/client";

type Metric = Schemas["MetricSeries"];

/** What we say about a metric ourselves. `label` is the one of config/concept_map.yaml, which the API sends. */
export type About = { metric: string; label: string; short: string; sentence: string };

/** What stands together in the table of all metrics, in the order of a report. */
export const METRIC_GROUPS: readonly { name: string; metrics: readonly About[] }[] = [
  {
    name: "Income",
    metrics: [
      {
        metric: "revenue",
        label: "Revenue",
        short: "Revenue",
        sentence: "What the company earned from selling, before any costs.",
      },
      {
        metric: "cost_of_revenue",
        label: "Cost of revenue",
        short: "Cost of revenue",
        sentence: "What it cost to make or deliver what was sold.",
      },
      {
        metric: "gross_profit",
        label: "Gross profit",
        short: "Gross profit",
        sentence: "Revenue minus the cost of revenue.",
      },
      {
        metric: "rnd_expense",
        label: "Research and development expense",
        short: "R&D",
        sentence: "What was spent on research and development.",
      },
      {
        metric: "operating_income",
        label: "Operating income",
        short: "Operating income",
        sentence: "Profit from the business itself, before interest and taxes.",
      },
      {
        metric: "net_income",
        label: "Net income attributable to the parent",
        short: "Net income",
        sentence: "What is left for the shareholders after all costs, interest and taxes.",
      },
    ],
  },
  {
    name: "Cash flow",
    metrics: [
      {
        metric: "operating_cash_flow",
        label: "Operating cash flow",
        short: "Operating cash flow",
        sentence: "Cash that the daily business brought in.",
      },
      {
        metric: "capex",
        label: "Capital expenditure",
        short: "Capex",
        sentence: "Cash spent on buildings, machines and other long-lasting things.",
      },
      {
        metric: "dividends_paid",
        label: "Dividends paid",
        short: "Dividends paid",
        sentence: "Cash paid out to shareholders as dividends.",
      },
    ],
  },
  {
    name: "Balance sheet",
    metrics: [
      {
        metric: "total_assets",
        label: "Total assets",
        short: "Total assets",
        sentence: "Everything the company owns, on one day.",
      },
      {
        metric: "total_liabilities",
        label: "Total liabilities",
        short: "Total liabilities",
        sentence: "Everything it owes, on one day.",
      },
      {
        metric: "shareholders_equity",
        label: "Shareholders' equity",
        short: "Equity",
        sentence: "What is left of the assets after what is owed.",
      },
      {
        metric: "cash",
        label: "Cash and cash equivalents",
        short: "Cash",
        sentence: "Cash, and what can be turned into cash very quickly.",
      },
      {
        metric: "long_term_debt",
        label: "Long-term debt (noncurrent)",
        short: "Long-term debt",
        sentence: "Debt that is due in more than a year.",
      },
    ],
  },
  {
    name: "Per share",
    metrics: [
      {
        metric: "eps_diluted",
        label: "Diluted earnings per share",
        short: "EPS (diluted)",
        sentence: "Net income for each share, counting shares that may still be created.",
      },
      {
        metric: "dividends_per_share",
        label: "Dividends declared per share",
        short: "Dividend per share",
        sentence: "The dividend declared for one share.",
      },
      {
        metric: "diluted_shares",
        label: "Weighted-average diluted shares",
        short: "Diluted shares",
        sentence: "The average number of shares in the period, counting those that may still be created.",
      },
      {
        metric: "shares_outstanding",
        label: "Shares outstanding",
        short: "Shares outstanding",
        sentence: "How many shares existed on the day they were counted.",
      },
    ],
  },
];

export const ALL_METRICS: readonly About[] = METRIC_GROUPS.flatMap(({ metrics }) => metrics);

/** The label for a button, a chart or a card; a metric that is new here keeps the API's. */
export function shortLabel(metric: string, label = metric): string {
  return ALL_METRICS.find((about) => about.metric === metric)?.short ?? label;
}

/** Its full label, for a receipt. */
export const labelOf = (metric: string): string =>
  ALL_METRICS.find((about) => about.metric === metric)?.label ?? metric;

/** The plain sentence about the metric with this full label. */
export function sentenceOf(label: string): string | undefined {
  return ALL_METRICS.find((about) => about.label === label)?.sentence;
}

export type MetricGroup = { name: string; metrics: Metric[] };

/** The metrics in their groups. One that no group knows is not lost: it comes last. */
export function groupMetrics(metrics: Metric[]): MetricGroup[] {
  const known = new Set(ALL_METRICS.map(({ metric }) => metric));
  const groups = METRIC_GROUPS.map(({ name, metrics: members }) => ({
    name,
    metrics: members.flatMap((wanted) => metrics.filter(({ metric }) => metric === wanted.metric)),
  }));
  groups.push({ name: "Other", metrics: metrics.filter(({ metric }) => !known.has(metric)) });
  return groups.filter((group) => group.metrics.length > 0);
}

/** The metric that an address asks for; the first one, revenue, if it asks for none that we have. */
export function chosenMetric(metrics: Metric[], asked: string | string[] | null | undefined): Metric | undefined {
  return metrics.find(({ metric }) => metric === asked) ?? metrics[0];
}
