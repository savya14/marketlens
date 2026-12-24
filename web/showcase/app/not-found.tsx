import type { Metadata } from "next";

import { Page } from "@/components/page";
import { getCompanies } from "@/lib/api/server";

import { NotHere } from "../components/not-here";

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
      <NotHere companies={companies} />
    </Page>
  );
}
