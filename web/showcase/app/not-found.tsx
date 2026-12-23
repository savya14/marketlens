import type { Metadata } from "next";
import Link from "next/link";

import { Notice } from "@/components/notice";
import { buttonStyle } from "@/components/ui/button";
import { getCompanies } from "@/lib/api/server";

import { ShowcaseHeader } from "../components/showcase-header";

export const metadata: Metadata = { title: "Not found" };

/** GitHub Pages shows it for every address it does not have, as 404.html. */
export default async function NotFound() {
  const companies = await getCompanies();
  return (
    <>
      <ShowcaseHeader companies={companies} />
      <main
        id="content"
        tabIndex={-1}
        className="mx-auto w-full max-w-show flex-1 px-4 pt-8 pb-20 outline-none sm:px-6 lg:px-8"
      >
        <Notice
          title="Not found"
          actions={
            <>
              <Link href="/" prefetch={false} className={buttonStyle({ variant: "primary" })}>
                See what is here
              </Link>
              <Link href="/#install" prefetch={false} className={buttonStyle()}>
                Install the full app
              </Link>
            </>
          }
        >
          <p>
            This site does not have that page. It has {companies.length} companies and their newest
            reports; the full app has 50 companies and all of their reports since 2019.
          </p>
        </Notice>
      </main>
    </>
  );
}
