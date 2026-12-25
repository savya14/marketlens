"use client"; // It marks the place the visitor is at, and filters the list of companies in place.

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type MouseEvent, type ReactNode, useEffect, useId } from "react";

import type { Listed } from "@/components/company-picker";
import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import { setQuery, useQuery } from "@/lib/address";
import { loadCompanies, useCompanies } from "@/lib/companies";
import { wantsStillness } from "@/lib/motion";
import { askedSector, inSectors, sectorPage, sectorSlug, sectorUrl } from "@/lib/search";
import { cn } from "@/lib/utils";

export type Place = {
  href: string;
  label: string;
  icon: ReactNode;
  /** Other addresses that belong to this place, by their first part: "/companies" to the list at "/". */
  within?: string[];
  /** It is the list of all companies, so their number stands beside it. */
  counts?: boolean;
  /** How many things there are, if they are something else. */
  count?: number;
};

/** Where one can go. The two sites have different places, so they come from the layout. */
export type Places = {
  /** The way out of the sidebar, above everything else. */
  home?: Place;
  groups: { name: string; places: Place[] }[];
  /** The page with the table of companies, which a sector filters. */
  list: string;
  /** Each sector has a page of its own; without them it filters that table. */
  sectorPages?: boolean;
};

/** The table of companies on that page. */
export const LIST_ID = "companies";

/** An address without the slash that a static file server wants at its end. */
const plain = (path: string) => (path.length > 1 ? path.replace(/\/$/, "") : path);

/** `page` for the place itself, `true` for a page inside it, nothing otherwise (ARIA `aria-current`). */
export function currentAt(
  { href, within = [] }: Pick<Place, "href" | "within">,
  path: string,
): "page" | "true" | undefined {
  const at = plain(path);
  if (at === href) return "page";
  const inside = within.includes(at) || [href, ...within].some((start) => start !== "/" && at.startsWith(`${start}/`));
  return inside ? "true" : undefined;
}

/** The places of a site, and the sectors of its companies, each with the number of them. */
export function NavLinks({
  places: { home, groups, list, sectorPages = false },
  companies: given,
  className,
}: {
  places: Places;
  /** The companies, where there is no API to ask for them. */
  companies?: Listed[];
  className?: string;
}) {
  const path = usePathname() ?? "";
  const shared = useCompanies();
  const companies = given ?? shared.companies;
  const error = given ? undefined : shared.error;
  const asked = useQuery().get("sector");
  const sectors = inSectors(companies ?? []).filter(({ sector }) => sector !== null);
  const here = !sectorPages && plain(path) === list;
  const chosen = here ? askedSector(companies ?? [], asked) : undefined;

  useEffect(() => {
    if (given === undefined) void loadCompanies();
  }, [given]);

  /** On the page with the table a sector filters it at once, and the table comes into view. */
  function filter(event: MouseEvent, sector: string) {
    if (!here || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    setQuery({ sector: sector === chosen ? undefined : sectorSlug(sector) });
    document
      .getElementById(LIST_ID)
      ?.scrollIntoView({ block: "start", behavior: wantsStillness() ? "instant" : "smooth" });
  }

  const row = (place: Place) => (
    <Row
      key={place.href}
      {...place}
      count={place.counts ? companies?.length : place.count}
      of={place.counts ? "companies" : undefined}
      current={currentAt(place, path)}
    />
  );
  return (
    <nav aria-label="Main" className={className}>
      {home && <ul>{row(home)}</ul>}
      {groups.map(({ name, places }) => (
        <Group key={name} name={name}>
          {places.map(row)}
        </Group>
      ))}
      <Group name="Sectors" className="noscript:hidden">
        {sectors.map(({ sector, companies: members }) => (
          <Row
            key={sector}
            href={sectorPages ? sectorPage(sector ?? "") : `${sectorUrl(sector ?? "", list)}#${LIST_ID}`}
            icon={<SectorIcon sector={sector} />}
            label={sector ?? ""}
            count={members.length}
            of={members.length === 1 ? "company" : "companies"}
            current={
              sectorPages ? currentAt({ href: sectorPage(sector ?? "") }, path) : sector === chosen ? "true" : undefined
            }
            onClick={(event) => filter(event, sector ?? "")}
            stays={here}
          />
        ))}
        {companies === undefined && error === undefined && (
          <li>
            <span className="sr-only">Loading the sectors…</span>
            {[24, 27, 25, 14, 18, 20, 18, 30, 17, 19, 14].map((width, at) => (
              <span key={at} className="flex h-8.5 items-center gap-2 px-2 pointer-coarse:h-11">
                <Skeleton className="size-4" />
                <Skeleton className="h-3 narrow:hidden" style={{ width: `${width / 4}rem` }} />
              </span>
            ))}
          </li>
        )}
        {error !== undefined && (
          <li className="px-2 py-1 text-caption text-ink-2 narrow:hidden">
            <p role="alert" className="mb-2">
              The sectors could not be loaded.
            </p>
            <Button onClick={loadCompanies}>Try again</Button>
          </li>
        )}
      </Group>
    </nav>
  );
}

function Group({ name, className, children }: { name: string; className?: string; children: ReactNode }) {
  const id = useId();
  return (
    <div
      className={cn("side-group mt-4.5 first:mt-0", className)}
    >
      <p id={id} className="side-word side-title flex h-6 items-center px-2 text-micro font-medium tracking-[0.025em] whitespace-nowrap text-ink-2 uppercase">
        {name}
      </p>
      <ul aria-labelledby={id} className="side-list space-y-0.5">
        {children}
      </ul>
    </div>
  );
}

function Row({
  href,
  icon,
  label,
  count,
  of,
  current,
  onClick,
  stays,
}: Pick<Place, "href" | "icon" | "label"> & {
  count?: number;
  /** What is counted, for a screen reader. */
  of?: string;
  current: "page" | "true" | undefined;
  onClick?: (event: MouseEvent) => void;
  /** It changes this page in place. */
  stays?: boolean;
}) {
  return (
    <li>
      <Link
        href={href}
        prefetch={false}
        data-stays={stays ? "" : undefined}
        aria-current={current}
        data-name={label} // to be seen beside a narrow sidebar (components/side-names.tsx)
        onClick={onClick}
        className="side-row flex h-8 items-center gap-2 overflow-clip rounded-row px-2 text-sm transition-colors hover:bg-well active:bg-well-deep aria-[current]:bg-(--chosen) aria-[current]:font-medium pointer-coarse:h-11 pointer-coarse:text-base"
      >
        {icon}
        <span className="side-word whitespace-nowrap">{label}</span>
        {count !== undefined && (
          <span className="side-word ml-auto px-1 text-micro font-medium tabular-nums">
            <span className="sr-only">, </span>
            {count}
            {of && <span className="sr-only"> {of}</span>}
          </span>
        )}
      </Link>
    </li>
  );
}
