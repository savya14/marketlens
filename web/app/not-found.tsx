import type { Metadata } from "next";
import { connection } from "next/server";

import { LIST_ID } from "@/components/nav-links";
import { NotHere } from "@/components/not-here";
import { Page } from "@/components/page";
import { getCompanies } from "@/lib/api/server";

export const metadata: Metadata = { title: "Not found" };

export default async function NotFound() {
  await connection();
  // Also when the API does not answer, this page says that there is nothing here.
  const companies = await getCompanies().catch(() => []);
  return (
    <Page>
      <NotHere
        companies={companies.map(({ ticker, name, sector }) => ({ ticker, name, sector }))}
        all={`/#${LIST_ID}`}
        other={{ href: "/filings", label: "See all filings" }}
      >
        <p>There is no company or report at this address. It may be old or mistyped.</p>
      </NotHere>
    </Page>
  );
}
