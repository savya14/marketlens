import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { FilingHeading, FilingReader, NoText } from "@/components/filing-reader";
import { Page } from "@/components/page";
import { apiGet, FIRST_WINDOW, getFiling, ONE_DAY } from "@/lib/api/server";
import { hasPage } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { inFormOrder, whyNoText } from "@/lib/items";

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
  const code = typeof chosen === "string" ? chosen : undefined;
  const state = code && statuses[code];
  const withText = new Set(filing.sections.map(({ item_code }) => item_code));
  return (
    <Page>
      <FilingHeading filing={filing} companyHref={`/companies/${filing.ticker}`} />
      <FilingReader
        filing={filing}
        sections={codes.map((each) => ({
          code: each,
          href: `/filings/${filing.accession_no}?item=${each}`,
          hasText: withText.has(each),
        }))}
        chosen={state ? code : undefined}
        windows={code && withText.has(code) ? [await firstWindow(filing.accession_no, code)] : undefined}
        instead={
          <NoText filing={filing}>
            {code && state
              ? whyNoText(code, state)
              : hasPage(filing)
                ? "The text of this filing has not been read yet."
                : "MarketLens lists 8-Ks but does not store their text."}
          </NoText>
        }
      />
    </Page>
  );
}

function firstWindow(accession: string, item: string) {
  return apiGet(
    "/v1/filings/{accession}/sections/{item}",
    { path: { accession, item }, query: { length: FIRST_WINDOW } },
    ONE_DAY,
  );
}
