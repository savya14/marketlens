import { MARK } from "@/components/mark";
import { companyName } from "@/lib/company-names";
import { type CompanyRow, largestBy } from "@/lib/company-rows";
import { formatBillions, formatDate } from "@/lib/format";
import { ALL_METRICS, shortLabel } from "@/lib/metrics";
import { inSectors, sectorSlug } from "@/lib/search";

import { A4, type Font, Pdf, type Words } from "./pdf";
import { ABOUT_SECTORS } from "./sectors";
import { addressOf, HOST, FOLDER } from "./site";

/**
 * The report that the dashboard and each sector offer: the newest figures as a document that says itself what it shows, how
 * to read it, and how to check it. It is always light, because it is made to be printed and sent.
 */

export type Subject = {
  /** The sector that it is about; without one it is about all companies. */
  sector?: string;
  rows: CompanyRow[];
  metrics: string[];
  /** The day on which the SEC was asked last. */
  checked?: string;
};

/** marketlens-report.pdf, and marketlens-report-energy.pdf for a sector. */
export const reportName = (sector?: string) => `marketlens-report${sector ? `-${sectorSlug(sector)}` : ""}.pdf`;
export const reportPath = (sector?: string) => `${FOLDER}/report/${reportName(sector)}`;

const [INK, QUIET, LINE, FILM, PALE, SOFT] = ["#10121a", "#565c70", "#dfe2ea", "#2a3fb8", "#e9ecfb", "#f6f7fa"];
const EDGE = 40;
const WIDE = A4.width - 2 * EDGE;
const BOTTOM = A4.height - 58;
const LARGEST = 10;
/** The columns of the table: the right edge of each. The first two are the company and the day its year ended. */
const [DAY_AT, FIRST_AT, COLUMN] = [EDGE + 196, EDGE + 249, (WIDE - 249) / 5];
const [HEAD, ROW] = [27, 25];

export function writeReport({ sector, rows, metrics, checked }: Subject, fonts: { display: Font; text: Font }): Buffer {
  const about = sector === undefined ? undefined : ABOUT_SECTORS[sector];
  const title = sector ?? `${rows.length} US companies`;
  const pdf = new Pdf({
    title: `MarketLens report: ${title}`,
    subject: "The newest yearly figures, each with a link to its filing at the SEC",
    made: checked,
  });
  const words = (size: number, colour = INK, more: Partial<Words> = {}): Words => ({ font: fonts.text, size, colour, ...more });
  const heading = (size: number, colour = INK): Words => ({ font: fonts.display, size, colour });

  /** A text of more than one line. It returns where the next thing can begin. */
  const passage = (text: string, x: number, y: number, width: number, look: Words, high: number): number => {
    const lines = look.font.wrap(text, look.size, width);
    lines.forEach((line, at) => pdf.text(line, x, y + at * high, look));
    return y + lines.length * high;
  };

  // The first page begins with what this is.
  pdf.addPage();
  pdf.box(0, 0, A4.width, 164, FILM);
  pdf.shape(MARK.pages, EDGE, 34, 20 / 94, "#ffffff");
  pdf.shape(MARK.lens, EDGE, 34, 20 / 94, "#ffffff");
  pdf.text("marketlens", EDGE + 28, 50.5, heading(19, "#ffffff"));
  pdf.link(EDGE, 32, 130, 24, addressOf("/"));
  pdf.text(title, EDGE, 104, heading(36, "#ffffff"));
  pdf.text("The newest yearly figures, each with a link to its filing.", EDGE, 126, words(12, "#ffffff"));
  if (checked) pdf.text(`Checked with the SEC on ${formatDate(checked)}`, EDGE, 143, words(9.5, "#d4daf8"));

  // How to read it, in three columns.
  const third = (WIDE - 2 * 22) / 3;
  const notes: [string, string][] = [
    ["What it shows", `${count(metrics.length)} figures for each company, from its newest fiscal year in our data, in billions of US dollars.`],
    ["How to check a number", "Click it. It opens the report at the SEC that the number came from."],
    ["What a dash means", "We do not have this figure for this company. It does not mean zero."],
  ];
  let y = 194;
  y = Math.max(
    ...notes.map(([name, text], at) => {
      const x = EDGE + at * (third + 22);
      pdf.text(name, x, y, heading(12.5));
      return passage(text, x, y + 17, third, words(9, QUIET), 13);
    }),
  );
  y += 12;

  const rule = () => {
    pdf.box(EDGE, y, WIDE, 0.75, LINE);
    y += 26;
  };
  const newPage = () => {
    pdf.addPage();
    y = 58;
  };
  if (about) {
    rule();
    pdf.text("About this sector", EDGE, y, heading(16));
    y = passage(about.what, EDGE, y + 19, WIDE, words(10), 14.5) + 6;
    for (const { title: name, text } of about.reading) {
      pdf.text(name, EDGE, y + 4, words(10));
      y = passage(text, EDGE, y + 18, WIDE, words(9, QUIET), 13) + 6;
    }
    y += 6;
  }

  // The largest, as bars.
  const largest = largestBy(rows, "revenue", LARGEST);
  if (largest.length > 1) {
    rule();
    pdf.text("Largest by revenue", EDGE, y, heading(16));
    pdf.text("In billions of US dollars", EDGE + WIDE, y, words(8.5, QUIET, { align: "right" }));
    y += 14;
    const most = Number(largest[0]!.value.value);
    const [from, room] = [EDGE + 138, WIDE - 138 - 92];
    for (const { row, value } of largest) {
      const bar = Math.max(1.5, (Number(value.value) / most) * room);
      pdf.text(companyName(row.ticker, row.name), EDGE, y + 11.5, words(9));
      pdf.box(from, y + 3, bar, 11, FILM);
      const wide = pdf.text(formatBillions(value.value), from + bar + 7, y + 11.5, words(9, INK, { inColumn: true }));
      pdf.link(from, y, bar + 7 + wide, 17, value.source_url);
      pdf.text(`FY${value.fiscal_year}`, EDGE + WIDE, y + 11.5, words(8, QUIET, { align: "right" }));
      y += 17;
    }
    y += 16;
  }

  // What each figure is: before the tables of all companies, and below the one of a sector.
  const meanings = () => {
    if (y + 26 + 21 + metrics.length * 16 > BOTTOM + 16) newPage();
    else rule();
    pdf.text("What the figures mean", EDGE, y, heading(16));
    y += 21;
    for (const metric of metrics) {
      pdf.text(shortLabel(metric), EDGE, y, words(9.5));
      pdf.text(ALL_METRICS.find((each) => each.metric === metric)?.sentence ?? "", EDGE + 138, y, words(9.5, QUIET));
      y += 16;
    }
  };
  if (sector === undefined) {
    meanings();
    newPage();
  } else if (y + 26 + 11 + HEAD + rows.length * ROW + 18 + 26 + 21 + metrics.length * 16 > BOTTOM + 16) newPage();
  else rule(); // there is room for the table and what it means

  // The figures themselves, a table for each sector. A table that has room on one page is not cut.
  for (const { sector: name, companies } of inSectors(rows)) {
    const high = 11 + HEAD + companies.length * ROW;
    if (y > 58 && y + Math.min(high, BOTTOM - 58) > BOTTOM) newPage();
    pdf.text(sector === undefined ? (name ?? "Other") : "The figures", EDGE, y, heading(16));
    y += 11;
    headOf(pdf, metrics, y, words(7.5, QUIET, { align: "right" }));
    y += HEAD;
    const ordered = [...companies].sort((a, b) => Number(b.values.revenue?.value ?? 0) - Number(a.values.revenue?.value ?? 0));
    for (const row of ordered) {
      if (y + ROW > BOTTOM) {
        newPage();
        headOf(pdf, metrics, y, words(7.5, QUIET, { align: "right" }));
        y += HEAD;
      }
      rowOf(row);
    }
    y += sector === undefined ? 34 : 18;
  }
  if (sector !== undefined) meanings();

  function rowOf(row: CompanyRow): void {
    const values = metrics.map((metric) => row.values[metric]);
    const newest = values.flatMap((value) => value ?? []).sort((a, b) => b.period_end.localeCompare(a.period_end))[0];
    pdf.text(companyName(row.ticker, row.name), EDGE + 6, y + 11, words(9));
    pdf.text(row.stale === undefined ? row.ticker : `${row.ticker}, not refreshed today`, EDGE + 6, y + 20, words(7, QUIET));
    pdf.link(EDGE, y, 130, ROW, addressOf(`/companies/${row.ticker}`));
    if (newest) {
      pdf.text(`FY${newest.fiscal_year}`, DAY_AT, y + 11, words(8.5, INK, { align: "right" }));
      pdf.text(formatDate(newest.period_end), DAY_AT, y + 20, words(7, QUIET, { align: "right" }));
    }
    values.forEach((value, at) => {
      const right = FIRST_AT + at * COLUMN - 4;
      if (!value) return pdf.text("–", right, y + 14, words(9, QUIET, { align: "right" }));
      const older = value.fiscal_year !== newest?.fiscal_year;
      const line = y + (older ? 11 : 14);
      const wide = pdf.text(formatBillions(value.value), right, line, words(9, INK, { align: "right", inColumn: true }));
      pdf.box(right - wide, line + 2, wide, 0.6, "#a9b4ec");
      if (older) pdf.text(`of FY${value.fiscal_year}`, right, y + 21, words(6.5, QUIET, { align: "right" }));
      pdf.link(right - wide - 3, y + 1, wide + 6, ROW - 2, value.source_url);
    });
    y += ROW;
    pdf.box(EDGE, y - 0.25, WIDE, 0.5, LINE);
  }

  // The foot of every page, when their number is known.
  const site = HOST.replace("https://", "") + FOLDER;
  for (let page = 0; page < pdf.length; page++) {
    pdf.box(EDGE, A4.height - 42, WIDE, 0.5, LINE, page);
    pdf.text("Research only, not investment advice. Data from SEC EDGAR filings.", EDGE, A4.height - 27, words(7.5, QUIET), page);
    pdf.text(`${site}   ·   ${page + 1} of ${pdf.length}`, EDGE + WIDE, A4.height - 27, words(7.5, QUIET, { align: "right" }), page);
  }
  return pdf.finish();
}

const count = (number: number) => ["No", "One", "Two", "Three", "Four", "Five", "Six"][number] ?? String(number);

/** The head of a table: a pale strip with the name of each column, in two lines if one is too long. */
function headOf(pdf: Pdf, metrics: string[], y: number, look: Words): void {
  pdf.box(EDGE, y, WIDE, HEAD - 2, SOFT);
  pdf.text("Company", EDGE + 6, y + 15.5, { ...look, align: "left" });
  pdf.text("Year ended", DAY_AT, y + 15.5, look);
  metrics.forEach((metric, at) => {
    const lines = look.font.wrap(shortLabel(metric), look.size, COLUMN - 6);
    lines.forEach((line, row) => pdf.text(line, FIRST_AT + at * COLUMN - 4, y + (lines.length > 1 ? 11 : 15.5) + row * 9, look));
  });
  pdf.box(EDGE, y + HEAD - 2.5, WIDE, 0.75, PALE);
}
