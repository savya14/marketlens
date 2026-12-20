import Link from "next/link";

import { TextLink } from "@/components/text-link";

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto flex max-w-5xl items-baseline gap-6 px-4 py-4">
        <Link href="/" prefetch={false} className="text-lg font-semibold">
          MarketLens
        </Link>
        <nav aria-label="Main" className="flex gap-4 text-sm">
          <TextLink href="/">Companies</TextLink>
          <TextLink href="/compare">Compare</TextLink>
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="border-t">
      <p className="mx-auto max-w-5xl px-4 py-6 text-sm text-muted-foreground">
        Research only, not investment advice. Data from SEC EDGAR filings.
      </p>
    </footer>
  );
}
