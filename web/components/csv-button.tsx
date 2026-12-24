"use client"; // The file is made in the browser, from the figures of the page.

import { useEffect, useState } from "react";

import { CheckIcon, DownloadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import type { Schemas } from "@/lib/api/client";
import type { Period } from "@/lib/api/server";
import { csvName, toCsv } from "@/lib/csv";
import { saveFile } from "@/lib/save";

const THANKS_MS = 2_000;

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
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!saved) return;
    const timer = setTimeout(() => setSaved(false), THANKS_MS);
    return () => clearTimeout(timer);
  }, [saved]);

  function download() {
    saveFile(csvName(ticker, period), "text/csv", toCsv(metrics));
    setSaved(true);
  }
  return (
    <>
      <Button onClick={download} className="noscript:hidden print:hidden">
        {saved ? <CheckIcon className="draws" /> : <DownloadIcon />}
        <span className="max-sm:hidden">Download as CSV</span>
        <span className="sm:hidden">CSV</span>
      </Button>
      <span role="status" className="sr-only">
        {saved && `${csvName(ticker, period)} is saved`}
      </span>
    </>
  );
}
