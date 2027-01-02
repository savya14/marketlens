import type { Schemas } from "@/lib/api/client";

type Value = Schemas["MetricValue"];

/** A reported value in dollars; a test changes what it is about. */
export function metricValue(changes: Partial<Value> = {}): Value {
  return {
    fiscal_year: 2025,
    fiscal_period: "FY",
    period_start: "2024-01-29",
    period_end: "2025-01-26",
    value: "130497000000",
    unit: "USD",
    derivation: "reported",
    restated: false,
    split_factor: "1",
    unit_scale: "1",
    mixed_basis: false,
    source_concept: "us-gaap:Revenues",
    source_accession: "0001045810-25-000023",
    source_url: "https://www.sec.gov/source",
    served_from: null,
    count_date: null,
    ...changes,
  };
}
