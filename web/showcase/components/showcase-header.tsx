import Link from "next/link";

import { Brand } from "@/components/brand";
import { SearchButton } from "@/components/command-palette";
import { DashboardIcon } from "@/components/icons";
import { SkipLink } from "@/components/site-header";
import { ThemeSwitch } from "@/components/theme";
import { cn } from "@/lib/utils";

/** Frosted glass (app/hero.css): brighter under the pointer. */
const KEY =
  "on-glass film-key inline-flex size-(--key) items-center justify-center gap-[0.45em] rounded-window text-(length:--key-text) font-semibold tracking-[-0.01em] transition-colors [&>svg]:size-[1.09em] pointer-coarse:size-(--key) bg-(--glass) text-on-film-deep hover:bg-(--glass-lit) hover:text-on-film-deep active:bg-(--glass-lit)";

/**
 * The bar of the start page, on the film. All other pages have the sidebar, with the same brand. The bar belongs to its
 * page and has no name for the page changes: the next page covers it, and nothing in it flies.
 */
export function ShowcaseHeader() {
  return (
    <>
      <SkipLink />
      <header className="film-bar text-on-film-deep [--focus:var(--on-film-deep)] print:hidden">
        <Brand inverted className="h-(--brand) gap-[0.28em] text-(length:--brand) leading-none"
          markClassName="size-[0.75em]"
        />
        <nav aria-label="Pages" className="ml-auto">
          <Link href="/dashboard" prefetch={false} className={cn(KEY, "w-auto px-[0.85em] pointer-coarse:w-auto max-[26rem]:[&>svg]:hidden")}>
            <DashboardIcon />
            Dashboard
          </Link>
        </nav>
        <SearchButton look="icon" className={KEY} />
        <ThemeSwitch className={cn(KEY, "noscript:hidden")} />
      </header>
    </>
  );
}
