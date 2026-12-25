"use client"; // The file for programs is made in the browser, from the figures of the page.

import { useState } from "react";

import { BracesIcon, DownloadIcon } from "@/components/icons";
import { Button, buttonStyle } from "@/components/ui/button";
import type { CompanyRow } from "@/lib/company-rows";
import { rowsToJson } from "@/lib/csv";
import { saveFile } from "@/lib/save";

/** The newest figures of these companies to take along: for a program, and as a report to read, print and send. */
export function RowsFiles({
  rows,
  metrics,
  report,
  name: of = "companies",
}: {
  rows: CompanyRow[];
  metrics: string[];
  /** The address of the report. It was made with the pages (app/report/). */
  report: string;
  /** Which companies they are, for the name of the file. */
  name?: string;
}) {
  const [saved, setSaved] = useState("");

  function save(name: string, type: string, text: string) {
    saveFile(name, type, text);
    setSaved(name);
  }
  return (
    <div className="flex gap-2 print:hidden">
      <Button
        variant="soft"
        size="small"
        className="noscript:hidden"
        onClick={() => save(`marketlens-${of}.json`, "application/json", rowsToJson(rows, metrics))}
      >
        <BracesIcon />
        Download JSON
      </Button>
      <a
        href={report}
        download
        title="A PDF that explains each figure and links it to its filing"
        className={buttonStyle({ variant: "dark", size: "small" })}
      >
        <DownloadIcon />
        Download report
      </a>
      <span role="status" className="sr-only">
        {saved && `${saved} is saved`}
      </span>
    </div>
  );
}
