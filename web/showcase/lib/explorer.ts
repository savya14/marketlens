import type { Schemas } from "@/lib/api/client";
import { getCompanies, getFinancials } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { filingPeriod } from "@/lib/filings";
import { itemName, itemNumber } from "@/lib/items";
import { paragraphsOf } from "@/lib/paragraphs";

import { reportsOf, sectionHref, wholeSection } from "./demo";

type Report = Schemas["FilingDetail"];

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

/** A company in the window of the start page: its key figures and its newest annual report. */
export type Entry = {
  ticker: string;
  name: string;
  metrics: Schemas["MetricSeries"][];
  annual?: { label: string; href: string; sections: EntrySection[] };
  /** A report that is newer than the annual one. */
  newer?: { label: string; href: string };
};

/** Enough to fill the window; the rest is one click away. */
const ENOUGH = 900;

/**
 * The beginning of a section: whole lines, without the title that the window shows itself. The last one is
 * cut at a word, and says so.
 */
export function beginningOf(lines: string[], number: string, enough = ENOUGH): string[] {
  const text = lines.map((line) => line.trim()).filter(Boolean);
  const from = text[0]?.toLowerCase().startsWith(number.toLowerCase()) ? 1 : 0;
  const taken: string[] = [];
  let room = enough;
  for (const line of text.slice(from)) {
    if (line.length > room) {
      const cut = line.slice(0, room).lastIndexOf(" ");
      if (cut > 40) taken.push(`${line.slice(0, cut).replace(/[\s,;:.]+$/, "")} …`);
      break;
    }
    taken.push(line);
    room -= line.length;
  }
  return taken;
}

async function sectionsOf(report: Report): Promise<EntrySection[]> {
  return Promise.all(
    report.sections.map(async (section) => {
      const { item_code: code, char_count: characters } = section;
      const number = itemNumber(code);
      const lines = paragraphsOf(await wholeSection(report.accession_no, code));
      return {
        code,
        number,
        name: itemName(code),
        href: sectionHref(report, section),
        characters,
        lines: beginningOf(lines, number),
      };
    }),
  );
}

/** All companies of the site. `first` is the one that the page tells its story with. */
export async function entries(first: string): Promise<Entry[]> {
  const companies = await getCompanies();
  const all = await Promise.all(
    companies.map(async ({ ticker, name }): Promise<Entry> => {
      const [{ metrics }, reports] = await Promise.all([
        getFinancials(ticker, "annual"),
        reportsOf(ticker),
      ]);
      const label = (report: Report) => `${report.form_type} ${filingPeriod(report)}`;
      const annual = reports.find(({ form_type }) => form_type === "10-K");
      const [newest] = reports;
      return {
        ticker,
        name: name ?? ticker,
        metrics: metrics.filter(({ metric }) => KEY_METRICS.includes(metric)),
        annual: annual && {
          label: label(annual),
          href: `/filings/${annual.accession_no}`,
          sections: await sectionsOf(annual),
        },
        newer:
          newest && newest !== annual
            ? { label: label(newest), href: `/filings/${newest.accession_no}` }
            : undefined,
      };
    }),
  );
  return all.sort((a, b) => Number(b.ticker === first) - Number(a.ticker === first));
}

/** The receipt in the window, as in app/hero.css: at most this wide, and never closer to the edge than this. */
const RECEIPT = { width: 368, edge: 12 };

/**
 * Where the receipt of the value under the lens lies: beside it if there is room, else under it. Its edge never goes
 * through a line of text: it covers all of the header (`top` is where that begins), or the row below the value.
 */
export function receiptBy(
  lens: { x: number; y: number; width: number; height: number },
  frame: { width: number; top: number },
): { x: number; y: number } {
  const farthest = frame.width - Math.min(RECEIPT.width, frame.width - 2 * RECEIPT.edge) - RECEIPT.edge;
  const beside = lens.x + lens.width + 18;
  if (beside <= farthest) return { x: beside, y: frame.top + 5 };
  return { x: Math.min(lens.x, farthest), y: lens.y + lens.height + 1 };
}
