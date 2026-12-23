"use client"; // It marks the place the visitor is at.

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type Place = {
  href: string;
  label: string;
  icon: ReactNode;
  /** Other addresses that belong to this place, by their first part: "/companies" to the list at "/". */
  within: string[];
};

/** `page` for the place itself, `true` for a page inside it, nothing otherwise (ARIA `aria-current`). */
export function currentAt(place: Pick<Place, "href" | "within">, path: string): "page" | "true" | undefined {
  if (path === place.href) return "page";
  const inside = [place.href, ...place.within].some(
    (start) => start !== "/" && path.startsWith(`${start}/`),
  );
  return inside ? "true" : undefined;
}

export function NavLinks({ places, className }: { places: Place[]; className?: string }) {
  const path = usePathname();
  return (
    <nav aria-label="Main" className={className}>
      <ul className="flex h-full">
        {places.map((place) => (
          <li key={place.href} className="flex-1 md:flex-none">
            <Link
              href={place.href}
              prefetch={false}
              aria-current={currentAt(place, path)}
              className={cn(
                "relative flex h-full flex-col items-center justify-center gap-0.5 text-micro font-medium text-ink-2 transition-colors hover:text-ink md:px-3 md:text-sm",
                "after:absolute after:inset-x-6 after:top-0 after:h-0.5 after:bg-film after:opacity-0 md:after:inset-x-3 md:after:top-auto md:after:bottom-0",
                "aria-current:text-ink aria-current:after:opacity-100",
              )}
            >
              <span className="md:hidden">{place.icon}</span>
              {place.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
