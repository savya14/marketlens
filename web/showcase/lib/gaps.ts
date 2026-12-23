import { REPOSITORY } from "./demo";

/**
 * What is known to be wrong in the data, in plain words: a choice from "Known gaps in the data" in
 * docs/STATUS.md, each with what shows it. When one of them is fixed, or a new one matters more, change this list
 * and its date.
 */

/** The day on which each entry was last checked against the data. */
export const GAPS_ON = "2026-12-23";

export const ALL_GAPS = `${REPOSITORY}/blob/main/docs/STATUS.md#known-gaps-in-the-data-full-list-with-causes-in-the-archive`;

export type Line = {
  /** What stands in the margin: the number of the line in the section, or a period. */
  mark: string;
  text: string;
  /** What is wrong with it. The line is marked. */
  wrong?: string;
};

export type Gap = {
  id: string;
  /** The mistake as a sentence, and where it is. */
  title: string;
  where: string;
  /** Why it is wrong. */
  why: string;
  source: { text: string; href: string };
  evidence: {
    /** Where the lines come from; the last part is what they show. */
    path: [string, string];
    /** Word for word from a filing, or stored values. */
    kind: "filing" | "data";
    lines: Line[];
  };
};

/** On a phone a window shows only the first mistake, the line before it and a few after it. */
export function isNear(lines: Line[], at: number): boolean {
  const first = lines.findIndex(({ wrong }) => wrong !== undefined);
  return at >= first - 1 && at <= first + 4;
}

const ARCHIVES = "https://www.sec.gov/Archives/edgar/data";

export const GAPS: Gap[] = [
  {
    id: "visa",
    title: "A dividend of Visa is wrong",
    where: "V · fiscal 2021",
    why: "We show the dividend of one quarter as that of the whole year. Visa's own data has it that way, and our check had no quarter of that year to compare it with.",
    source: {
      text: "Open the filing of Visa",
      href: `${ARCHIVES}/1403161/000140316121000060/0001403161-21-000060-index.htm`,
    },
    evidence: {
      path: ["companies/V/financials/", "dividends_per_share"],
      kind: "data",
      lines: [
        { mark: "Q1 2020", text: "0.30" },
        { mark: "Q2 2020", text: "0.30" },
        { mark: "Q3 2020", text: "0.30" },
        { mark: "Q4 2020", text: "0.30" },
        { mark: "FY 2021", text: "0.32", wrong: "one quarter, shown as four" },
        { mark: "Q1 2022", text: "0.375" },
        { mark: "Q2 2022", text: "0.375" },
        { mark: "Q3 2022", text: "0.375" },
        { mark: "Q1 2023", text: "0.45" },
        { mark: "Q2 2023", text: "0.45" },
        { mark: "Q3 2023", text: "0.45" },
        { mark: "Q1 2024", text: "0.52" },
        { mark: "Q2 2024", text: "0.52" },
      ],
    },
  },
  {
    id: "deere",
    title: "Sections of Deere end too early",
    where: "DE · 10-K since fiscal 2022",
    why: "Management's discussion stops at a heading in the middle of it. In the report for fiscal 2025 we have 35,725 characters, and 32,605 are only in the original.",
    source: {
      text: "Open the filing of Deere",
      href: `${ARCHIVES}/315189/000110465925122321/de-20251102x10k.htm`,
    },
    evidence: {
      path: ["filings/0001104659-25-122321/", "Item 7"],
      kind: "filing",
      lines: [
        { mark: "368", text: "● the likelihood of recoverability from future taxable income" },
        { mark: "369", text: "● reversal of deferred tax liabilities" },
        { mark: "370", text: "● tax planning strategies" },
        {
          mark: "371",
          text: "Valuation allowances are established when we determine that the deferred tax benefit may not be realized. The recoverability analysis requires significant judgment and relies on estimates. The valuation allowance as of November 2, 2025, was $1.6 billion. Changes in foreign income tax laws, income for certain jurisdictions, or our tax structure could impact the valuation allowance balance.",
        },
        {
          mark: "372",
          text: "Some tax positions contain significant uncertainties. These positions may be challenged or disallowed by taxing authorities. If it is likely the position will be disallowed, no tax benefit is recorded. If it is likely the position will be sustained, a tax benefit is recognized. The ultimate resolution could take many years. This may result in a payment that is significantly different from the original estimate.",
        },
        { mark: "373", text: "See Note 8 for further information on income taxes." },
        { mark: "", text: "", wrong: "Our text ends here. The report goes on for 32,605 characters." },
      ],
    },
  },
  {
    id: "tables",
    title: "Tables in the reader lose their columns",
    where: "every report",
    why: "The reader shows the text of a report. A table keeps its words and its numbers, but the columns and their headings run into each other.",
    source: {
      text: "Open the filing of NVIDIA",
      href: `${ARCHIVES}/1045810/000104581026000021/nvda-20260125.htm`,
    },
    evidence: {
      path: ["filings/0001045810-26-000021/", "Item 7"],
      kind: "filing",
      lines: [
        { mark: "24", text: "Fiscal Year 2026 Summary" },
        { mark: "25", text: "Year Ended Jan 25, 2026 Jan 26, 2025" },
        { mark: "26", text: "Change" },
        { mark: "27", text: "($ in millions, except per share data)" },
        {
          mark: "28",
          text: "Revenue $ 215,938 $ 130,497 Up 65%",
          wrong: "three columns in one line",
        },
        { mark: "29", text: "Gross margin 71.1 % 75.0 % -3.9 pts" },
        { mark: "30", text: "Operating expenses $ 23,076 $ 16,405 Up 41%" },
        { mark: "31", text: "Operating income $ 130,387 $ 81,453 Up 60%" },
        { mark: "32", text: "Net income $ 120,067 $ 72,880 Up 65%" },
        { mark: "33", text: "Net income per diluted share $ 4.90 $ 2.94 Up 67%" },
        { mark: "34", text: "Revenue for fiscal year 2026 was $215.9 billion, up 65% from a year ago." },
      ],
    },
  },
  {
    id: "jpmorgan",
    title: "JPMorgan's discussion is missing",
    where: "JPM · all 24 quarterly reports",
    why: "In its quarterly reports, management's discussion has no title that our rules know, so they do not find it. Its annual reports have it.",
    source: {
      text: "Open the filing of JPMorgan",
      href: `${ARCHIVES}/19617/000162828026069523/jpm-20260930.htm`,
    },
    evidence: {
      path: ["companies/JPM/filings/", "10-Q"],
      kind: "data",
      lines: [
        { mark: "Q3 2026", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
        { mark: "Q2 2026", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
        { mark: "Q1 2026", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
        { mark: "Q3 2025", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
        { mark: "Q2 2025", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
        { mark: "Q1 2025", text: "Item 1A found" },
        { mark: "", text: "Item 2", wrong: "not found" },
      ],
    },
  },
];
