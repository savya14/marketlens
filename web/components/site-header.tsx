import Link from "next/link";
import type { ReactNode } from "react";

import { DataStatus } from "@/components/data-status";
import { Mark } from "@/components/mark";
import { NavLinks, type Place } from "@/components/nav-links";
import { ThemeSwitch } from "@/components/theme";

/** The first thing that the Tab key reaches on a page. */
export function SkipLink() {
  return (
    <a
      href="#content"
      className="sr-only z-50 rounded-control bg-film px-4 py-2 text-sm font-medium text-on-film focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
    >
      Skip to the content
    </a>
  );
}

/** The mark and the name, as the way to the start page. `inverted` is for the film. */
export function Brand({ inverted }: { inverted?: boolean }) {
  return (
    <Link
      href="/"
      prefetch={false}
      className="mr-2 flex h-11 items-center gap-2.5 text-base font-semibold tracking-tight md:mr-4"
    >
      <Mark inverted={inverted} />
      MarketLens
    </Link>
  );
}

/**
 * The bar at the top; on a phone its places move to a bar at the bottom, where a thumb reaches them.
 * `children` is the search. The places come from outside, because the showcase has fewer of them.
 */
export function SiteHeader({ places, children }: { places: Place[]; children?: ReactNode }) {
  return (
    <>
      <SkipLink />
      <header className="sticky top-0 z-30 border-b border-line bg-bg low:static">
        <div className="mx-auto flex h-(--bar) max-w-app items-center gap-2 px-4 sm:px-6 lg:px-8">
          <Brand />
          <NavLinks places={places} className="hidden h-full md:block" />
          <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-1 sm:gap-2">
            {children}
            <ThemeSwitch className="noscript:hidden" />
          </div>
        </div>
      </header>
      <NavLinks
        places={places}
        className="fixed inset-x-0 bottom-0 z-30 h-14 border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] md:hidden"
      />
    </>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-line pb-14 md:pb-0">
      <div className="mx-auto flex max-w-app flex-col gap-x-8 gap-y-1 px-4 py-6 text-caption text-ink-2 sm:px-6 md:flex-row md:justify-between lg:px-8">
        <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
        <DataStatus />
      </div>
    </footer>
  );
}
