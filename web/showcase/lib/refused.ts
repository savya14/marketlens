import { TOTALS } from "./measured";

/**
 * Values that the rules of docs/specs/xbrl-facts.md (6.6, 6.7) refuse: one real case for each rule. All figures are
 * from the filings that the rows link to, read on Dec 24, 2026 in the stored facts; the counts are of the whole data.
 */

export type Source = { form: "10-K" | "10-Q"; filed: string; href: string };

export type CaseRow = { label: string; value: string; from?: Source };

export type Case = {
  id: string;
  /** How many values this rule leaves out. */
  count: number;
  title: string;
  /** Whose value it is, and which one. */
  where: string;
  why: string;
  /** What the digits are. */
  unit: string;
  /** The figures as filed, and the one that is not shown. */
  rows: CaseRow[];
  refused: CaseRow;
};

const filed = (cik: number, accession: string, form: Source["form"], day: string): Source => ({
  form,
  filed: day,
  href: `https://www.sec.gov/Archives/edgar/data/${cik}/${accession.replaceAll("-", "")}/${accession}-index.htm`,
});

const [GE, VISA, INTEL, TJX] = [40545, 1403161, 50863, 109198];

export const REFUSED: Case[] = [
  {
    id: "apart",
    count: 62,
    title: "Two numbers that do not fit",
    where: "GE Aerospace · R&D, fourth quarter of 2022",
    why: "GE changed the figure for the year again in 2025, but not the one for its first nine months. What is left between them is not a quarter.",
    unit: "in millions of dollars",
    rows: [
      { label: "The year 2022", value: "808", from: filed(GE, "0000040545-25-000015", "10-K", "2025-02-03") },
      {
        label: "− its first nine months",
        value: "1,269",
        from: filed(GE, "0000040545-23-000238", "10-Q", "2023-10-24"),
      },
    ],
    refused: { label: "= the fourth quarter", value: "−461" },
  },
  {
    id: "below",
    count: 28,
    title: "A year below its own quarters",
    where: "Visa · dividend per share, fiscal 2026",
    why: "Visa's data gives the dividend of one quarter also for the whole year. Three of its quarters alone are more than that.",
    unit: "in dollars",
    rows: [
      { label: "First quarter", value: "0.67", from: filed(VISA, "0001403161-26-000045", "10-Q", "2026-01-30") },
      { label: "Second quarter", value: "0.67", from: filed(VISA, "0001403161-26-000079", "10-Q", "2026-04-29") },
      { label: "Third quarter", value: "0.67", from: filed(VISA, "0001403161-26-000104", "10-Q", "2026-07-29") },
    ],
    refused: {
      label: "The whole year",
      value: "0.67",
      from: filed(VISA, "0001403161-26-000134", "10-K", "2026-11-05"),
    },
  },
  {
    id: "meaning",
    count: TOTALS.lostToTags,
    title: "One word, two meanings",
    where: "Intel · cash, first quarter of 2025",
    why: "For this quarter, Intel's data has cash only together with restricted cash. That is another number, as the end of the year shows, so it does not go into the same row.",
    unit: "in millions of dollars",
    rows: [
      { label: "Cash, end of 2025", value: "14,265", from: filed(INTEL, "0000050863-26-000011", "10-K", "2026-01-23") },
      {
        label: "With restricted cash",
        value: "14,712",
        from: filed(INTEL, "0000050863-26-000011", "10-K", "2026-01-23"),
      },
    ],
    refused: {
      label: "With restricted cash, first quarter",
      value: "8,947",
      from: filed(INTEL, "0000050863-25-000074", "10-Q", "2025-04-25"),
    },
  },
  {
    id: "zero",
    count: 2,
    title: "Less than nothing",
    where: "TJX · dividends paid, fourth quarter of fiscal 2021",
    why: "A later report rounded the year to whole millions. Nobody pays a dividend of less than zero.",
    unit: "in dollars",
    rows: [
      {
        label: "The year",
        value: "278,000,000",
        from: filed(TJX, "0000109198-23-000004", "10-K", "2023-03-29"),
      },
      {
        label: "− its first nine months",
        value: "278,250,000",
        from: filed(TJX, "0000109198-20-000027", "10-Q", "2020-12-01"),
      },
    ],
    refused: { label: "= the fourth quarter", value: "−250,000" },
  },
];
