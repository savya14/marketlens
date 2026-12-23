import { CommandPalette } from "@/components/command-palette";
import type { Listed } from "@/components/company-picker";
import { CompareIcon, OutIcon } from "@/components/icons";
import { NavLinks, type Place } from "@/components/nav-links";
import { Brand, SkipLink } from "@/components/site-header";
import { ThemeSwitch } from "@/components/theme";
import { cn } from "@/lib/utils";

import { REPOSITORY } from "../lib/demo";

const PLACES: Place[] = [
  { href: "/compare", label: "Compare", icon: <CompareIcon />, within: [] },
  { href: "/#install", label: "Install", icon: null, within: [] },
];

/**
 * The bar of the showcase. On the start page it lies on the film and has no search, because the hero is one;
 * everywhere else it is the bar of the app with the five companies in its search.
 */
export function ShowcaseHeader({ companies, onFilm = false }: { companies?: Listed[]; onFilm?: boolean }) {
  return (
    <>
      <SkipLink />
      <header
        className={cn(
          "z-30",
          onFilm ? "ground-film absolute inset-x-0 top-0" : "sticky top-0 border-b border-line bg-bg",
        )}
      >
        <div
          className={cn(
            "mx-auto flex h-(--bar) items-center gap-2 px-4 sm:px-6 lg:px-8",
            onFilm ? "max-w-show md:h-18" : "max-w-app",
          )}
        >
          <Brand inverted={onFilm} />
          <NavLinks places={PLACES} className="hidden h-full md:block" />
          <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-1 sm:gap-2">
            {companies && (
              <CommandPalette views={[{ label: "Overview", href: "/companies/TICKER" }]} companies={companies} />
            )}
            <a
              href={REPOSITORY}
              className="inline-flex h-9 items-center gap-1.5 px-3 text-sm font-medium text-ink-2 transition-colors hover:text-ink max-md:hidden"
            >
              GitHub
              <OutIcon />
            </a>
            <ThemeSwitch className="noscript:hidden" />
          </div>
        </div>
      </header>
    </>
  );
}
