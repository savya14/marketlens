import type { Metadata } from "next";
import Link from "next/link";

import { Notice } from "@/components/notice";
import { buttonStyle } from "@/components/ui/button";

export const metadata: Metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <Notice
      title="Not found"
      actions={
        <>
          <Link href="/" className={buttonStyle({ variant: "primary" })}>
            See all companies
          </Link>
          <Link href="/filings" className={buttonStyle()}>
            See all filings
          </Link>
        </>
      }
    >
      <p>
        There is no company or filing at this address. MarketLens covers 50 US companies, and has
        their annual and quarterly reports.
      </p>
    </Notice>
  );
}
