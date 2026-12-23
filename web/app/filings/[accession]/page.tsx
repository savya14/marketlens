import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { filingPeriod } from "@/components/filings-table";
import { SectionText } from "@/components/section-text";
import { SecLink, TextLink } from "@/components/text-link";
import { apiGet, FIRST_WINDOW, getFiling, ONE_DAY } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { inFormOrder, itemName, itemNumber, whyNoText } from "@/lib/items";

type Props = {
  params: Promise<{ accession: string }>;
  searchParams: Promise<{ item?: string | string[] }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  const filing = await getFiling((await params).accession);
  return { title: `${filing.ticker} ${filing.form_type}, filed ${formatDate(filing.filing_date)}` };
}

export default async function FilingPage({ params, searchParams }: Props) {
  await connection();
  const filing = await getFiling((await params).accession);
  const { item } = await searchParams;
  const statuses = filing.item_statuses ?? {};
  const codes = inFormOrder(Object.keys(statuses));
  const chosen = item ?? filing.sections[0]?.item_code ?? codes[0];
  // Checked here against the filing, so an invented Item costs no request.
  if (item !== undefined && (typeof item !== "string" || !codes.includes(item))) notFound();
  const state = typeof chosen === "string" ? statuses[chosen] : undefined;
  const hasText = filing.sections.some((section) => section.item_code === chosen);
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
      {typeof chosen !== "string" || state === undefined ? (
        <p>The text of this filing has not been read yet. The original is on sec.gov.</p>
      ) : (
        <div className="gap-10 md:grid md:grid-cols-[14rem_1fr]">
          <nav aria-label="Sections" className="mb-8 text-sm">
            <ul className="space-y-3">
              {codes.map((code) => (
                <li key={code}>
                  {code === chosen ? (
                    <span aria-current="page" className="font-semibold">
                      {itemNumber(code)}
                    </span>
                  ) : (
                    <TextLink href={`/filings/${filing.accession_no}?item=${code}`}>
                      {itemNumber(code)}
                    </TextLink>
                  )}
                  <span className="block text-muted-foreground">
                    {itemName(code)}
                    {statuses[code]?.status !== "found" && " (no text here)"}
                  </span>
                </li>
              ))}
            </ul>
          </nav>
          <article className="min-w-0">
            <h2 className="mb-1 text-lg font-semibold">
              {itemNumber(chosen)}: {itemName(chosen)}
            </h2>
            {hasText ? (
              <>
                <p className="mb-5 text-sm text-muted-foreground">
                  Plain text taken from the filing. Tables lose their columns; see the original for
                  their layout.
                </p>
                <Section accession={filing.accession_no} item={chosen} />
              </>
            ) : (
              <p className="mt-3">
                {whyNoText(chosen, state)} <SecLink href={filing.sec_url}>Read the original</SecLink>
                .
              </p>
            )}
          </article>
        </div>
      )}
    </>
  );
}

async function Section({ accession, item }: { accession: string; item: string }) {
  const first = await apiGet(
    "/v1/filings/{accession}/sections/{item}",
    { path: { accession, item }, query: { length: FIRST_WINDOW } },
    ONE_DAY,
  );
  // The key starts the text afresh when the reader opens another section.
  return <SectionText key={`${accession} ${item}`} initial={[first]} />;
}
