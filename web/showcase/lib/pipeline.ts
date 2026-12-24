import type { Schemas } from "@/lib/api/client";
import { formatCount, formatDate } from "@/lib/format";
import { periodLabel } from "@/lib/periods";
import type { ReceiptSubject } from "@/lib/receipt";

import { TOTALS } from "./measured";

/**
 * The way of a number from the SEC to the page: what is asked at each step, with real values. The rules are
 * those of docs/specs/xbrl-facts.md (4, 6), docs/specs/item-parser.md (3, 4) and the code in ingestion/.
 */

type Value = Schemas["MetricValue"];

export type StepName =
  | "list"
  | "document"
  | "sections"
  | "figures"
  | "tag"
  | "quarter"
  | "restated"
  | "split"
  | "counted"
  | "receipt";

/** A name and what it has: a stored value with its receipt, or words. */
export type Row = { label: string } & ({ text: string } | { subject: ReceiptSubject });

export type Step = {
  id: StepName;
  name: string;
  question: string;
  /** What the rows below are about, when the names of the rows do not say it. */
  about?: string;
  rows: Row[];
  /** What this step leaves out or gets wrong. */
  miss?: { title: "Known miss here" | "Left out here" | "Known limit"; text: string };
  /** The rule of this step, in full sentences. */
  rule: string;
};

export type Phase = { name: string; lead: string; steps: Step[] };

/** Stored values that show a rule at work. Each can be missing: the data of the CI has fewer companies. */
export type Examples = {
  /** Whose figures they are, for the receipts; only the restated one is of another company. */
  company?: string;
  /** Revenue of the newest annual report, and the last quarter of that year. */
  revenue?: Value;
  quarter?: Value;
  counted?: Value;
  split?: Value;
  restated?: Value;
};

/**
 * What the examples are compared with. The API returns only what is shown, so these were read in the filings
 * on Dec 23, 2026; a card uses one only as long as the stored value belongs to it.
 */
const BEFORE = {
  /** Nine months, in the 10-Q of Nov 19, 2025 (0001045810-25-000230). */
  quarter: { year: 2026, nineMonths: "147811000000" },
  /** In the 10-K of Mar 18, 2022 (0001045810-22-000036); the split was on Jun 10, 2024. */
  split: { year: 2022, value: "3.85", factor: "10", day: "2024-06-10" },
  /** In the 10-K of Feb 5, 2019 (0001652044-19-000004); the later one is of Feb 4, 2020. */
  restated: { year: 2018, value: "26321000000", filed: "2019-02-05", again: "2020-02-04" },
};

/** Millions of dollars as a table has them. */
const inMillions = (value: string) => formatCount(Number(value.slice(0, -6)));

/** The parts of the subtraction, if they give the stored quarter; exact, because they are whole numbers. */
function quarterRows(year?: Value, quarter?: Value, company?: string): Row[] {
  const { nineMonths } = BEFORE.quarter;
  if (!year || !quarter || year.fiscal_year !== BEFORE.quarter.year) return [];
  if (BigInt(year.value) - BigInt(nineMonths) !== BigInt(quarter.value)) return [];
  return [
    { label: "The year", subject: { label: "Revenue", value: year, company } },
    { label: "− its first nine months", text: inMillions(nineMonths) },
    { label: "= the fourth quarter", subject: { label: "Revenue", value: quarter, company } },
  ];
}

function splitRows(value?: Value, company?: string): Row[] {
  const before = BEFORE.split;
  if (value?.fiscal_year !== before.year || value.split_factor !== before.factor) return [];
  return [
    { label: "In the filing", text: `$${before.value}` },
    { label: `Split ${before.factor} for 1`, text: formatDate(before.day) },
    { label: "Shown", subject: { label: "Diluted earnings per share", value, company } },
  ];
}

function restatedRows(value?: Value): Row[] {
  const before = BEFORE.restated;
  if (value?.fiscal_year !== before.year || !value.restated) return [];
  return [
    { label: `Filed ${formatDate(before.filed)}`, text: inMillions(before.value) },
    {
      label: `Filed ${formatDate(before.again)}`,
      subject: { label: "Operating income", value, company: "Alphabet" },
    },
  ];
}

export function phasesOf(
  { company, revenue, quarter, counted, split, restated }: Examples,
  annual?: Schemas["FilingDetail"],
): Phase[] {
  const risks = annual?.sections.find(({ section_kind }) => section_kind === "risk_factors");
  const file = annual?.sec_url.split("/").at(-1);
  const row = (label: string, text: string | undefined): Row[] => (text ? [{ label, text }] : []);
  return [
    {
      name: "Find",
      lead: "From the SEC, and from nowhere else.",
      steps: [
        {
          id: "list",
          name: "List the filings",
          question: "What has the company filed?",
          rows: [
            { label: "Source", text: "sec.gov submissions" },
            { label: "Reports so far", text: formatCount(TOTALS.reports) },
          ],
          miss: {
            title: "Known miss here",
            text: "An amended report (10-K/A) is not listed. Its figures still count.",
          },
          rule:
            "Every row is checked by its own filing date. If three companies in a row get no answer, the run stops, because then the SEC or the connection is down.",
        },
        {
          id: "document",
          name: "Keep the document",
          question: "Can we go back to the original?",
          rows: [...row("File", file), { label: "Requests", text: "8 a second at most" }],
          miss: {
            title: "Known miss here",
            text: "8-Ks are listed, but their text is not kept.",
          },
          rule:
            "The document is saved exactly as the SEC sends it, and it is never overwritten. The SEC allows ten requests a second. A download that fails is written down and tried again.",
        },
      ],
    },
    {
      name: "Read",
      lead: "Words from the document, figures from the company's own tags.",
      steps: [
        {
          id: "sections",
          name: "Find the sections",
          question: "Where does each part begin and end?",
          rows: [
            ...row("Item 1A", risks && `${formatCount(risks.char_count)} characters`),
            ...row(
              "Found by",
              risks && `its ${risks.parse_method}, ${Number(risks.parse_confidence)}`,
            ),
          ],
          miss: {
            title: "Known miss here",
            text: "Item 7 of Deere ends too early in every annual report since fiscal 2022.",
          },
          rule:
            "A heading begins a block with “Item” and a number. A line of the contents, a mention in a sentence and the head of a page do not count. A part that comes out too short is not shown.",
        },
        {
          id: "figures",
          name: "Take the figures",
          question: "What did the company report, to the last digit?",
          rows: [
            { label: "Source", text: "XBRL company facts" },
            { label: "Figures so far", text: formatCount(TOTALS.figures) },
          ],
          miss: {
            title: "Known miss here",
            text: "Tags that a company made up itself are not in the SEC's list.",
          },
          rule:
            "Each figure comes with its tag, its unit, its period and its filing, and none is ever deleted. No number is read out of the text of a report.",
        },
      ],
    },
    {
      name: "Check",
      lead: "Five questions, before a number may be shown.",
      steps: [
        {
          id: "tag",
          name: "Choose the tag",
          question: "Which of its tags is revenue?",
          rows: [
            { label: "Tags we know for it", text: String(TOTALS.revenueTags) },
            ...row("Used here", revenue?.source_concept),
          ],
          miss: {
            title: "Left out here",
            text: `${TOTALS.lostToTags} values, lost when a company went over to another tag.`,
          },
          rule:
            "Companies use different tags for the same thing, so the first one with a value counts. Where tags mean different things, such as cash with and without restricted cash, a company keeps one for all years.",
        },
        {
          id: "quarter",
          name: "Fill the missing quarter",
          question: "Where is the fourth quarter?",
          about: `${revenue ? `Revenue, ${periodLabel(revenue.fiscal_year, "FY")}` : "Revenue"}, in millions of dollars`,
          rows: quarterRows(revenue, quarter, company),
          miss: {
            title: "Left out here",
            text: `${TOTALS.refusedQuarters} quarters whose two figures do not fit together.`,
          },
          rule:
            "Most annual reports give only the whole year. We subtract only if both figures have the same tag and neither was changed later by more than 5%. Never for earnings per share.",
        },
        {
          id: "restated",
          name: "Notice a restatement",
          question: "Did a later filing change the number?",
          about: "Operating income of Alphabet, 2018, in millions of dollars",
          rows: [
            ...restatedRows(restated),
            { label: "Restated so far", text: `${TOTALS.restated} values` },
          ],
          rule:
            "A change of more than 0.1% counts; rounding and stock splits do not. We show the company's latest word and link the first filing that printed it.",
        },
        {
          id: "split",
          name: "Adjust for splits",
          question: "Is one share still one share?",
          about: "Earnings per share, fiscal 2022",
          rows: splitRows(split, company),
          rule:
            "Per-share figures are divided and numbers of shares multiplied, so that all years can be compared. No filing prints 0.385, and its receipt says so. A split that is not in our list stops the update of that company.",
        },
        {
          id: "counted",
          name: "Keep the day of a count",
          question: "How many shares, and on which day?",
          rows: counted
            ? [
                { label: "The year ended", text: formatDate(counted.period_end) },
                ...row("Counted on", counted.count_date ? formatDate(counted.count_date) : undefined),
                {
                  label: "Shares, in millions",
                  subject: { label: "Shares outstanding", value: counted, company },
                },
              ]
            : [],
          rule:
            "The number of shares stands on the first page of a report and is from a day some weeks after the period. We keep that day and mark the number.",
        },
      ],
    },
    {
      name: "Show",
      lead: "The number and its proof, together.",
      steps: [
        {
          id: "receipt",
          name: "Add the receipt",
          question: "Can you check it yourself?",
          rows: revenue
            ? [
                {
                  label: `Revenue, ${periodLabel(revenue.fiscal_year, revenue.fiscal_period)}`,
                  subject: { label: "Revenue", value: revenue, company },
                },
                { label: "From", text: revenue.source_accession },
              ]
            : [],
          miss: {
            title: "Known limit",
            text: "The link opens the filing, not the line in it.",
          },
          rule:
            "The number is a link to its filing on sec.gov. Its receipt has every digit, the period, the tag, and everything that was done to it on the way.",
        },
      ],
    },
  ];
}

/**
 * Sizes on the stage, in units. A unit is a pixel in a window 848 px high; the stage grows and shrinks with
 * the window (pipeline.css reads these numbers too). All cards of a phase stand in one frame.
 */
export const SIZE = {
  /** Before the first frame and after the last card. */
  side: 64,
  /** From the edge of a frame to its first card. */
  inset: 22,
  card: 292,
  gap: 56,
  /** Between two frames. */
  between: 78,
  frame: 490,
  /** From the top of a frame to its cards, and to the line that connects them. */
  cards: 92,
  line: 119,
  /** The two ends: how far away, how wide, and where the line reaches them. */
  away: 110,
  end: 317,
  shown: 24,
  left: 280,
  into: 26,
} as const;

export type Line = { from: number; to: number };

/** Where the lines are, along the track: from the right edge of a card to the left edge of the next. */
export function layoutOf(cards: number[]): { lines: Line[]; split: Line; width: number } {
  const lines: Line[] = [];
  let frame: number = SIZE.side;
  let edge = 0;
  for (const count of cards) {
    for (let card = 0; card < count; card += 1) {
      const left = frame + SIZE.inset + card * (SIZE.card + SIZE.gap);
      if (edge > 0) lines.push({ from: edge, to: left });
      edge = left + SIZE.card;
    }
    frame = edge + SIZE.inset + SIZE.between;
  }
  const end = edge + SIZE.inset + SIZE.away;
  return { lines, split: { from: edge, to: end }, width: end + SIZE.end + SIZE.side };
}

/** A curve between two heights that leaves and arrives level. */
export function curve({ from, to }: Line, start: number, end: number): string {
  const middle = (from + to) / 2;
  return `M${from} ${start}C${middle} ${start} ${middle} ${end} ${to} ${end}`;
}

/**
 * How much of a line is still to be drawn, for `stroke-dashoffset` on a path of length 1. `--front` is the
 * front of the drawing in units; before a script has set it, everything is drawn.
 */
export const undrawn = ({ from, to }: Line) =>
  `calc((1 - clamp(0, (var(--front, 99999) - ${from}) / ${to - from}, 1)) * 1px)`;

/** A label comes in over 40 units. */
export const seen = (at: number) => `clamp(0, (var(--front, 99999) - ${at}) / 40, 1)`;
