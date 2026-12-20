import { SecLink, TextLink } from "@/components/text-link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { periodLabel } from "@/lib/periods";

type Filing = Schemas["FilingItem"];

export function filingPeriod({ fiscal_year, fiscal_period }: Filing): string {
  return fiscal_year === null || fiscal_period === null
    ? "—"
    : periodLabel(fiscal_year, fiscal_period);
}

/** Filings as the API orders them. `withCompany` is for a list of several companies' filings. */
export function FilingsTable({
  filings,
  withCompany = false,
}: {
  filings: Filing[];
  withCompany?: boolean;
}) {
  if (filings.length === 0) {
    return <p className="text-sm text-muted-foreground">No filings yet.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Filed</TableHead>
          {withCompany && <TableHead>Company</TableHead>}
          <TableHead>Form</TableHead>
          <TableHead>Fiscal period</TableHead>
          <TableHead>Period end</TableHead>
          <TableHead>Original</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {filings.map((filing) => (
          <TableRow key={filing.accession_no}>
            <TableCell>{formatDate(filing.filing_date)}</TableCell>
            {withCompany && (
              <TableCell>
                <TextLink href={`/companies/${filing.ticker}`}>{filing.ticker}</TextLink>{" "}
                <span className="text-muted-foreground">{filing.company_name}</span>
              </TableCell>
            )}
            <TableCell>
              <TextLink
                href={`/filings/${filing.accession_no}`}
                aria-label={`${filing.ticker} ${filing.form_type} filed ${formatDate(filing.filing_date)}`}
              >
                {filing.form_type}
              </TextLink>
            </TableCell>
            <TableCell>{filingPeriod(filing)}</TableCell>
            <TableCell>
              {filing.period_of_report ? formatDate(filing.period_of_report) : "—"}
            </TableCell>
            <TableCell>
              <SecLink href={filing.sec_url}>sec.gov</SecLink>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
