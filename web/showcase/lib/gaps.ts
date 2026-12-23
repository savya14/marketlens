import { REPOSITORY } from "./demo";

/**
 * What is known to be wrong in the data, in plain words: a choice from "Known gaps in the data" in
 * docs/STATUS.md. When one of them is fixed, or a new one matters more, change this list and its date.
 */

/** The day on which each entry was last checked against the data. */
export const GAPS_ON = "2026-12-23";

export const ALL_GAPS = `${REPOSITORY}/blob/main/docs/STATUS.md#known-gaps-in-the-data-full-list-with-causes-in-the-archive`;

export type Gap = {
  /** The mistake as a sentence. */
  title: string;
  text: string;
  source?: { text: string; href: string };
  /** What shows it: how much of a whole we have and how much is missing, or a line as the reader has it. */
  exhibit: { caption: string } & (
    | {
        kind: "part";
        shown: { share: number; figure?: string };
        /** In so many parts, when their size is known and their figures are not. */
        missing: { share: number; parts?: number };
      }
    | { kind: "line"; line: string }
  );
};

export const GAPS: Gap[] = [
  {
    title: "A dividend of Visa is wrong",
    text: "For fiscal 2021 we show the dividend of one quarter as that of the whole year. Visa's own data has it that way, and our check had no quarter to compare it with.",
    source: {
      text: "The filing on sec.gov",
      href: "https://www.sec.gov/Archives/edgar/data/1403161/000140316121000060/0001403161-21-000060-index.htm",
    },
    exhibit: {
      kind: "part",
      shown: { share: 1, figure: "$0.32" },
      missing: { share: 3, parts: 3 },
      caption: "Dividends per share of Visa, fiscal 2021: we show one quarter, and the year has four",
    },
  },
  {
    title: "Sections of Deere's reports end too early",
    text: "In its annual reports since fiscal 2022, management's discussion stops at a heading in the middle of it. The rest is only in the original.",
    source: {
      text: "The filing on sec.gov",
      href: "https://www.sec.gov/Archives/edgar/data/315189/000110465925122321/de-20251102x10k.htm",
    },
    exhibit: {
      kind: "part",
      shown: { share: 35_726 },
      missing: { share: 32_605 },
      caption: "Characters of that section in the report for fiscal 2025: what we have, and what is missing",
    },
  },
  {
    title: "Tables in the reader lose their columns",
    text: "The reader shows the text of a report. A table keeps its words and its numbers, but they follow each other in one line.",
    exhibit: {
      kind: "line",
      line: "Revenue $ 215,938 $ 130,497 Up 65%",
      caption: "A row of NVIDIA's report for fiscal 2026: two years and the change between them",
    },
  },
];
