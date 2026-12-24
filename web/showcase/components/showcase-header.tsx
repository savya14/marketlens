"use client"; // It stays while the pages change, and knows whether it lies on the film.

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Brand } from "@/components/brand";
import { SearchButton } from "@/components/command-palette";
import type { Listed } from "@/components/company-picker";
import { currentAt } from "@/components/nav-links";
import { Drawer } from "@/components/sidebar";
import { SkipLink } from "@/components/site-header";
import { ThemeSwitch } from "@/components/theme";
import { iconButton } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { PLACES } from "./places";

/** Frosted glass (app/hero.css): brighter under the pointer. */
const GLASS =
  "on-glass bg-(--glass) text-on-film-deep hover:bg-(--glass-lit) hover:text-on-film-deep active:bg-(--glass-lit)";

/** The bar of the showcase, the same on every page. On the start page it lies on the film. */
export function ShowcaseHeader({ companies }: { companies: Listed[] }) {
  const path = usePathname() ?? "";
  const onFilm = path === "/";
  const icon = cn("size-11 [&>svg]:size-5.5", onFilm && GLASS);
  return (
    <>
      <SkipLink />
      <header
        data-film={onFilm || undefined}
        className={cn(
          "site-bar z-30 print:hidden",
          onFilm
            ? "absolute inset-x-0 top-0 text-on-film-deep [--focus:var(--on-film-deep)]"
            : "sticky top-0 border-b border-line bg-bg low:static",
        )}
      >
        <div className={cn("flex items-center gap-2 px-(--gutter)", onFilm ? "h-18 sm:h-22" : "h-(--bar)")}>
          <Brand inverted={onFilm} className="bar-brand mr-auto text-[1.625rem] sm:text-[1.875rem]" markClassName="size-8" />
          <nav aria-label="Pages" className="bar-pages mr-1 flex gap-1 max-md:hidden">
            {PLACES.main.map((place) => (
              <Link
                key={place.href}
                href={place.href}
                prefetch={false}
                aria-current={currentAt(place, path)}
                className={iconButton(
                  cn(
                    "h-11 w-auto px-3.5 text-lead aria-[current]:bg-well aria-[current]:text-ink pointer-coarse:w-auto",
                    onFilm && "text-on-film-deep hover:bg-on-film-deep/18 hover:text-on-film-deep",
                  ),
                )}
              >
                {place.label}
              </Link>
            ))}
          </nav>
          <SearchButton look="icon" className={cn("bar-find lg:hidden", icon)} />
          <SearchButton
            look="field"
            className={cn(
              "bar-find max-w-56 max-lg:hidden",
              onFilm ? cn(GLASS, "h-11 border-0") : "h-10",
            )}
          />
          <ThemeSwitch className={cn("bar-theme max-md:hidden noscript:hidden", icon)} />
          <Drawer
            places={PLACES}
            companies={companies}
            side="right"
            className={cn("bar-menu md:hidden noscript:hidden", icon, !onFilm && "-mr-2")}
          />
        </div>
      </header>
    </>
  );
}
