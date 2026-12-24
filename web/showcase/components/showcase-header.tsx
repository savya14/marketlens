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

/** The bar of the showcase, the same on every page. On the start page it lies on the film. */
export function ShowcaseHeader({ companies }: { companies: Listed[] }) {
  const path = usePathname() ?? "";
  const onFilm = path === "/";
  const button = cn(
    "size-11 [&>svg]:size-5.5",
    onFilm && "text-on-film-deep hover:bg-on-film-deep/18 hover:text-on-film-deep",
  );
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
        <div className={cn("flex items-center gap-1 px-(--gutter)", onFilm ? "h-18 sm:h-22" : "h-(--bar)")}>
          <Brand inverted={onFilm} className="mr-auto text-[1.625rem] sm:text-[1.875rem]" markClassName="size-8" />
          <nav aria-label="Pages" className="mr-1 flex gap-1 max-md:hidden">
            {PLACES.main.map((place) => (
              <Link
                key={place.href}
                href={place.href}
                prefetch={false}
                aria-current={currentAt(place, path)}
                className={iconButton(
                  cn(button, "w-auto px-3.5 text-lead aria-[current]:text-ink aria-[current]:bg-well pointer-coarse:w-auto"),
                )}
              >
                {place.label}
              </Link>
            ))}
          </nav>
          <SearchButton look="icon" className={cn("lg:hidden", button)} />
          <SearchButton
            look="field"
            className={cn(
              "mr-1 h-10 max-w-56 max-lg:hidden",
              onFilm && "on-glass border-transparent bg-transparent text-on-film-deep hover:border-transparent hover:text-on-film-deep",
            )}
          />
          <ThemeSwitch className={cn("max-md:hidden noscript:hidden", button)} />
          <Drawer
            places={PLACES}
            companies={companies}
            side="right"
            className={cn("-mr-2 md:hidden noscript:hidden", button)}
          />
        </div>
      </header>
    </>
  );
}
