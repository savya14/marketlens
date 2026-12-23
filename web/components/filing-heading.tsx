import { filingPeriod } from "@/components/filings-table";
import { SecLink, TextLink } from "@/components/text-link";
import type { Schemas } from "@/lib/api/client";
import { formatDate } from "@/lib/format";

/** The head of a filing's page: whose it is, what it is, and where the original is. */
export function FilingHeading({ filing }: { filing: Schemas["FilingDetail"] }) {
  return (
    <>
      <p className="text-sm">
        <TextLink href={`/companies/${filing.ticker}`}>
          {filing.company_name ?? filing.ticker}
        </TextLink>
      </p>
      <h1 className="mt-1 text-2xl font-semibold">
        {filing.form_type}, {filingPeriod(filing)}
      </h1>
      <p className="mt-2 mb-8 text-sm text-muted-foreground">
        Filed {formatDate(filing.filing_date)}
        {filing.period_of_report && `, for the period ended ${formatDate(filing.period_of_report)}`}.{" "}
        <SecLink href={filing.sec_url}>Original on sec.gov</SecLink>
      </p>
    </>
  );
}
