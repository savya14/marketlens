import type { Metadata } from "next";

import { NotHere } from "@/components/not-here";
import { Page } from "@/components/page";
import { getCompanies } from "@/lib/api/server";

export const metadata: Metadata = { title: "Not found" };

/** GitHub Pages shows it for every address that it does not have, as 404.html. */
export default async function NotFound() {
  const companies = (await getCompanies()).map(({ ticker, name, sector }) => ({ ticker, name, sector }));
  return (
    <Page
      as="main"
      id="content"
      tabIndex={-1}
      className="mx-auto w-full max-w-app flex-1 px-(--gutter) pt-7 pb-20 outline-none"
    >
      <NotHere
        companies={companies}
        all="/companies"
        other={{ href: "/dashboard", label: "Open the dashboard" }}
        prepares
      >
        <p>
          The address may be old or mistyped. Reports are replaced here when a company files a newer one, so a link
          to an older report can end here too.
        </p>
      </NotHere>
    </Page>
  );
}
