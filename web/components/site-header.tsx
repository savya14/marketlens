import { Brand } from "@/components/brand";
import { SearchButton } from "@/components/command-palette";
import { DataStatus } from "@/components/data-status";
import type { Listed } from "@/components/company-picker";
import { NavLinks, type Places } from "@/components/nav-links";
import { Drawer, SidebarSwitch } from "@/components/sidebar";
import { ThemeSwitch } from "@/components/theme";

/** The first thing that the Tab key reaches on a page. */
export function SkipLink() {
  return (
    <a
      href="#content"
      data-stays="" // the browser takes the focus there
      className="sr-only z-50 rounded-control bg-film px-4 py-2 text-sm font-medium text-on-film focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
    >
      Skip to the content
    </a>
  );
}

/**
 * The sidebar: the brand and what belongs to the whole site at its top, then the places. On a small screen it is a bar at the top, and the places are in a drawer; without
 * JavaScript, which a drawer needs, they stand below the bar.
 */
export function SiteHeader({
  places,
  companies,
}: {
  places: Places;
  /** The companies, where there is no API to ask for them. */
  companies?: Listed[];
}) {
  return (
    <>
      <SkipLink />
      <header className="site-bar site-side z-30 border-line print:hidden max-lg:sticky max-lg:top-0 max-lg:border-b max-lg:bg-bg max-lg:low:static lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-64 lg:shrink-0 lg:flex-col lg:border-r lg:bg-band narrow:w-14 noscript:max-lg:static">
        <div className="flex items-center gap-1 px-2 max-lg:h-(--bar) sm:max-lg:px-4 lg:px-2 lg:pt-2 narrow:flex-col narrow:gap-0">
          <Drawer places={places} companies={companies} className="lg:hidden noscript:hidden" />
          <Brand
            className="bar-brand mr-auto h-10 gap-1.5 px-2 max-lg:text-[1.375rem] narrow:mr-0"
            markClassName="size-5 max-lg:size-6"
          >
            <span className="narrow:sr-only">marketlens</span>
          </Brand>
          <SearchButton look="icon" className="lg:hidden" />
          <ThemeSwitch className="bar-theme size-8 rounded-row text-ink noscript:hidden max-lg:size-9" />
          <SidebarSwitch className="size-8 rounded-row text-ink max-lg:hidden noscript:hidden" />
        </div>
        <div className="px-2 pt-1 max-lg:hidden">
          <SearchButton look="row">Search</SearchButton>
        </div>
        <NavLinks
          places={places}
          companies={companies}
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pt-0.5 pb-6 max-lg:hidden narrow:pt-0 noscript:max-lg:block noscript:max-lg:pt-0 noscript:max-lg:pb-3"
        />
      </header>
    </>
  );
}

export function SiteFooter() {
  return (
    <footer className="site-foot px-4 sm:px-6 lg:px-8 print:hidden">
      <div className="mx-auto mt-10 flex max-w-app flex-wrap justify-between gap-x-8 gap-y-1 border-t border-line py-5 text-caption text-ink-3">
        <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
        <DataStatus />
      </div>
    </footer>
  );
}
