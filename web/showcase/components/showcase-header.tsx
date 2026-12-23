import Link from "next/link";

import { CommandPalette } from "@/components/command-palette";
import type { Listed } from "@/components/company-picker";
import { CodeIcon, CompareIcon } from "@/components/icons";
import { Mark } from "@/components/mark";
import { SkipLink } from "@/components/site-header";
import { ThemeSwitch } from "@/components/theme";
import { iconButton } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { REPOSITORY } from "../lib/demo";

/** The mark and the name, in small letters as in the large one at the end of the page. */
export function Wordmark({ inverted = false }: { inverted?: boolean }) {
  return (
    <Link
      href="/"
      prefetch={false}
      className="mr-auto flex h-11 items-center gap-2.5 font-display text-[1.375rem] sm:text-[1.625rem]"
    >
      <Mark inverted={inverted} className="sm:size-7" />
      marketlens
    </Link>
  );
}

/** A button of glass, for the film. */
const GLASS =
  "on-glass h-11.75 rounded-[12px] text-on-film-deep hover:bg-on-film-deep/20 hover:text-on-film-deep";

/**
 * The bar of the showcase. On the start page it lies on the film and has no search, because the hero is one;
 * everywhere else it is a plain bar with the companies of this site in its search.
 */
export function ShowcaseHeader({ companies, onFilm = false }: { companies?: Listed[]; onFilm?: boolean }) {
  const button = onFilm ? cn(GLASS, "w-11.75") : undefined;
  return (
    <>
      <SkipLink />
      <header
        className={cn(
          "z-30",
          onFilm
            ? "absolute inset-x-0 top-0 text-on-film-deep [--focus:var(--on-film-deep)]"
            : "sticky top-0 border-b border-line bg-bg low:static",
        )}
      >
        <div
          className={cn(
            "flex items-center gap-2 px-(--gutter)",
            onFilm ? "h-20 sm:h-26 sm:gap-2.5" : "mx-auto h-(--bar) max-w-show",
          )}
        >
          <Wordmark inverted={onFilm} />
          {companies && (
            <CommandPalette views={[{ label: "Overview", href: "/companies/TICKER" }]} companies={companies} />
          )}
          <Link
            href="/compare"
            prefetch={false}
            className={iconButton(
              cn("w-auto px-3.5 max-sm:hidden", onFilm && cn(GLASS, "px-4.5 text-[0.9375rem]")),
            )}
          >
            <CompareIcon />
            Compare
          </Link>
          <a href={REPOSITORY} title="The code on GitHub" className={iconButton(button)}>
            <CodeIcon />
            <span className="sr-only">The code on GitHub</span>
          </a>
          <ThemeSwitch className={cn("noscript:hidden", button)} />
        </div>
      </header>
    </>
  );
}
