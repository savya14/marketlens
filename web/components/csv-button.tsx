"use client"; // The file is made in the browser, from the figures of the page.

import { DownloadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { csvName, toCsv } from "@/lib/csv";

/** All figures of a company by year or by quarter as a file for a spreadsheet: every digit, and where it is from. */
export function CsvButton({
  ticker,
  period,
  metrics,
}: {
  ticker: string;
  period: Period;
  metrics: Schemas["MetricSeries"][];
}) {
  function download() {
    const file = URL.createObjectURL(new Blob([toCsv(metrics)], { type: "text/csv;charset=utf-8" }));
    const link = Object.assign(document.createElement("a"), { href: file, download: csvName(ticker, period) });
    link.click();
    // Not at once: Safari reads the file a moment after the click.
    setTimeout(() => URL.revokeObjectURL(file), 10_000);
  }
  return (
    <Button onClick={download} className="noscript:hidden print:hidden">
      <DownloadIcon />
      <span className="max-sm:hidden">Download as CSV</span>
      <span className="sm:hidden">CSV</span>
    </Button>
  );
}
