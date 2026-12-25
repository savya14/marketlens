import type { Schemas } from "@/lib/api/client";
import { KEY_METRICS } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { filingPeriod } from "@/lib/filings";

type Report = Schemas["FilingDetail"];

/** A section of the newest annual report, with its first lines. */
export type EntrySection = {
  code: string;
  /** "Item 1A" and "Risk factors". */
  number: string;
  name: string;
  href: string;
  characters: number;
  /** How it begins, word for word. */
  lines: string[];
};

/** What the window needs of the data file of a company (app/data/). */
export type EntryData = {
  company: Pick<Schemas["CompanyProfile"], "ticker" | "name">;
  annual: Schemas["MetricSeries"][];
  reports: Report[];
  beginnings: EntrySection[];
};

/** A company in the window of the start page: its key figures and its newest reports. */
export type Entry = {
  ticker: string;
  name: string;
  metrics: Schemas["MetricSeries"][];
  annual?: { label: string; href: string; sections: EntrySection[] };
  /** A report that is newer than the annual one. */
  newer?: { label: string; href: string };
};

/** Also in the browser: the data of the first company is in the page, that of the others comes from their files. */
export function entryOf({ company: { ticker, name }, annual, reports, beginnings }: EntryData): Entry {
  const link = (report: Report) => ({
    label: `${report.form_type} ${filingPeriod(report)}`,
    href: `/filings/${report.accession_no}`,
  });
  const yearly = reports.find(({ form_type }) => form_type === "10-K");
  const [newest] = reports;
  return {
    ticker,
    name: companyName(ticker, name),
    metrics: annual.filter(({ metric }) => KEY_METRICS.includes(metric)),
    annual: yearly && { ...link(yearly), sections: beginnings },
    newer: newest && newest !== yearly ? link(newest) : undefined,
  };
}

/** The rows of an open company in the list: its figures, its annual report with the sections, a newer one, its page. */
export function rowOfLeaf(entry: Entry, section: string | undefined): number {
  if (section === undefined) return 0;
  return 2 + (entry.annual?.sections.findIndex(({ code }) => code === section) ?? 0);
}
