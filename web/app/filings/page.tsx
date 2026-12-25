import type { Metadata } from "next";
import { connection } from "next/server";

import { MoreFilings } from "@/components/more-filings";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { LinkSegments } from "@/components/ui/segments";
import { apiGet, getCompanies } from "@/lib/api/server";
import { filingsUrl, type Form, FORMS } from "@/lib/filings";

type Props = { searchParams: Promise<{ form?: string | string[] }> };

export const metadata: Metadata = { title: "Filings" };

const PAGE = 50;
const VIEWS: [form: Form | undefined, text: string][] = [
  [undefined, "10-K and 10-Q"],
  ["10-K", "10-K"],
  ["10-Q", "10-Q"],
  ["8-K", "8-K"],
];

export default async function FilingsPage({ searchParams }: Props) {
  await connection();
  const asked = (await searchParams).form;
  // One of three, or nothing: whatever else is in the address never reaches the API.
  const form = (Object.keys(FORMS) as Form[]).find((each) => each === asked);
  const [first, companies] = await Promise.all([
    apiGet("/v1/filings", { query: { form, limit: PAGE } }),
    getCompanies(),
  ]);
  const what = form === undefined ? "annual and quarterly report" : FORMS[form].toLowerCase();
  return (
    <Page>
      <PageHead
        title="Filings"
        actions={
          <LinkSegments
            label="Form"
            options={VIEWS.map(([view, text]) => ({
              href: filingsUrl(view),
              text,
              current: view === form,
            }))}
          />
        }
      >
        Every {what} of the {companies.length} companies, newest first.
        {form === "8-K" &&
          " MarketLens lists 8-Ks but does not store their text, so these links open sec.gov."}
      </PageHead>
      {/* The key begins a new list for another form. */}
      <MoreFilings key={form ?? "all"} form={form} first={first} pageSize={PAGE} />
    </Page>
  );
}
