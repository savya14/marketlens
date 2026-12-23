import Link from "next/link";

import { FormTag, Ticker } from "@/components/ui/tag";
import type { Schemas } from "@/lib/api/client";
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
              className="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors hover:bg-band"
            >
              <Ticker>{filing.ticker}</Ticker>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{filing.company_name ?? filing.ticker}</span>
                <span className="block text-caption text-ink-3 tabular-nums">{filingPeriod(filing)}</span>
              </span>
              <FormTag form={filing.form_type} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  ));
}
