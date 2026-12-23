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

/** The address of a section. The app and the showcase have different ones, so a page passes its own. */
export type SectionHref = (report: Report, section: Report["sections"][number]) => string;

export const sectionHref: SectionHref = ({ accession_no }, { item_code }) =>
  `/filings/${accession_no}?item=${item_code}`;
