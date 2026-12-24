"use client"; // The files are made in the browser, from the figures of the page.

import { useState } from "react";

import { BracesIcon, DownloadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import type { CompanyRow } from "@/lib/company-rows";
import { rowsToCsv, rowsToJson } from "@/lib/csv";
import { saveFile } from "@/lib/save";

/** The newest figures of these companies as a file, for a program or for a spreadsheet. */
export function RowsFiles({
  rows,
  metrics,
  name: of = "companies",
}: {
  rows: CompanyRow[];
  metrics: string[];
  /** Which companies they are, for the name of the file. */
  name?: string;
}) {
  const [saved, setSaved] = useState("");

  function save(name: string, type: string, text: string) {
    saveFile(name, type, text);
    setSaved(name);
  }
  return (
    <div className="flex gap-2 noscript:hidden print:hidden">
      <Button
        variant="soft"
        size="small"
        onClick={() => save(`marketlens-${of}.json`, "application/json", rowsToJson(rows, metrics))}
      >
        <BracesIcon />
        Download JSON
      </Button>
      <Button
        variant="dark"
        size="small"
        onClick={() => save(`marketlens-${of}.csv`, "text/csv", rowsToCsv(rows, metrics))}
      >
        <DownloadIcon />
        Download CSV
      </Button>
      <span role="status" className="sr-only">
        {saved && `${saved} is saved`}
      </span>
    </div>
  );
}
