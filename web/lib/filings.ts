import type { Schemas } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { periodLabel } from "@/lib/periods";

type Filing = Schemas["FilingItem"];
type Report = Schemas["FilingDetail"];

/** "FY2025" or "Q3 FY2025"; a dash for a filing that belongs to no fiscal period, such as an 8-K. */
export function filingPeriod({ fiscal_year, fiscal_period }: Filing): string {
  return fiscal_year === null || fiscal_period === null
    ? "—"
    : periodLabel(fiscal_year, fiscal_period);
}

/** What a link to a filing is called when its text is only "10-K". */
export function filingName({ ticker, form_type, filing_date }: Filing): string {
  return `${ticker} ${form_type} filed ${formatDate(filing_date)}`;
}

/** The forms we list, and what they are to somebody who does not know the numbers. */
export const FORMS = {
  "10-K": "Annual report",
  "10-Q": "Quarterly report",
  "8-K": "Current report",
} as const;
export type Form = keyof typeof FORMS;

/** "Annual report (10-K)", for a title and a list. In a tight place the form alone is enough. */
export function formName(form: string): string {
  return form in FORMS ? `${FORMS[form as Form]} (${form})` : form;
}

/** Only the text of these is stored; the others are read on sec.gov. */
export function hasPage({ form_type }: Filing): boolean {
  return form_type === "10-K" || form_type === "10-Q";
}

/** The filings of each day together. They come newest first, and stay in their order. */
export function groupByDay(filings: Filing[]): { day: string; filings: Filing[] }[] {
  const days: { day: string; filings: Filing[] }[] = [];
  for (const filing of filings) {
    const last = days.at(-1);
    if (last?.day === filing.filing_date) last.filings.push(filing);
    else days.push({ day: filing.filing_date, filings: [filing] });
  }
  return days;
}

/** The page of all filings, or of one form. */
export function filingsUrl(form: Form | undefined): string {
  return form === undefined ? "/filings" : `/filings?form=${form}`;
}

/** The address of a section. The app and the showcase have different ones, so a page passes its own. */
export type SectionHref = (report: Report, section: Report["sections"][number]) => string;

export const sectionHref: SectionHref = ({ accession_no }, { item_code }) =>
  `/filings/${accession_no}?item=${item_code}`;
