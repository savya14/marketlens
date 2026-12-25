import Link from "next/link";

import { CompanyTile } from "@/components/company-logo";
import { FormTag } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { filingName, filingPeriod, groupByDay } from "@/lib/filings";
import { formatDate } from "@/lib/format";

/** The newest reports beside something else: whose they are and for when, under the day they were filed. */
export function LatestFilings({ filings }: { filings: Schemas["FilingItem"][] }) {
  if (filings.length === 0) {
    return (
      <p className="border-t border-line px-4 py-3 text-sm text-ink-2">
        No filings yet. They come with the next update.
      </p>
    );
  }
  return groupByDay(filings).map(({ day, filings: filed }) => (
    <div key={day}>
      <h3 className="border-y border-line bg-band px-4 py-1 text-micro/5 text-ink-2">{formatDate(day)}</h3>
      <ul className="divide-y divide-line">
        {filed.map((filing) => (
          <li key={filing.accession_no}>
            <Link
              href={`/filings/${filing.accession_no}`}
              prefetch={false}
              aria-label={filingName(filing)}
              className="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors hover:bg-band active:bg-film-soft focus-visible:-outline-offset-2"
            >
              <CompanyTile ticker={filing.ticker} name={filing.company_name} className="size-8.5" />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">
                  {companyName(filing.ticker, filing.company_name)}
                </span>
                <span className="block text-caption text-ink-3">
                  {filing.ticker} · {filingPeriod(filing)}
                  {filing.period_of_report && `, to ${formatDate(filing.period_of_report)}`}
                </span>
              </span>
              <FormTag form={filing.form_type} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  ));
}
