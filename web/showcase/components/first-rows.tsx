"use client"; // It can be sorted, like the table of the dashboard.

import { useState } from "react";

import { CompanyTable } from "@/components/company-table";
import type { CompanyRow } from "@/lib/company-rows";
import { type Sort, sortCompanies } from "@/lib/search";

/** A few rows of the table of the dashboard. */
export function FirstRows({ rows, metrics, reports }: { rows: CompanyRow[]; metrics: string[]; reports: string[] }) {
  const [sort, setSort] = useState<Sort>({ by: metrics[0] ?? "name", down: true });
  const valueOf = (ticker: string, metric: string) =>
    rows.find((row) => row.ticker === ticker)?.values[metric]?.value;
  return (
    <CompanyTable
      rows={sortCompanies(rows, sort, valueOf)}
      metrics={metrics}
      narrow={metrics[0] ?? ""}
      sort={sort}
      onSort={(by) => setSort({ by, down: sort.by === by ? !sort.down : metrics.includes(by) })}
      reports={new Set(reports)}
    />
  );
}
