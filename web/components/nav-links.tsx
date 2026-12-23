"use client"; // It marks the place the visitor is at, and asks for the companies to count them.

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense, useEffect, useId } from "react";

import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import { loadCompanies, useCompanies } from "@/lib/companies";
import { askedSector, inSectors, sectorUrl } from "@/lib/search";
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

type Props = { places: Place[]; className?: string };

/** The places of the app, and the sectors of its companies, each with the number of them. */
export function NavLinks(props: Props) {
  return (
    // The page for what does not exist is built before anybody asks for it, so it has no address to read.
    <Suspense fallback={<Lists {...props} />}>
      <ListsAtAddress {...props} />
    </Suspense>
  );
}

function ListsAtAddress(props: Props) {
  return <Lists {...props} asked={useSearchParams().get("sector")} />;
}

function Lists({ places, className, asked }: Props & { asked?: string | null }) {
  const path = usePathname();
  const { companies, error } = useCompanies();
  const sectors = inSectors(companies ?? []).filter(({ sector }) => sector !== null);
  const chosen = path === "/" ? askedSector(companies ?? [], asked) : undefined;

  useEffect(() => void loadCompanies(), []);

  return (
    <nav aria-label="Main" className={className}>
      <Group name="Research">
        {places.map((place) => (
          <Row
            key={place.href}
            href={place.href}
            icon={place.icon}
            label={place.label}
            count={place.href === "/" ? companies?.length : undefined}
            current={chosen === undefined ? currentAt(place, path) : undefined}
          />
        ))}
      </Group>
      <Group name="Sectors" className="noscript:hidden">
        {sectors.map(({ sector, companies: members }) => (
          <Row
            key={sector}
            href={sectorUrl(sector ?? "")}
            icon={<SectorIcon sector={sector} />}
            label={sector ?? ""}
            count={members.length}
            current={sector === chosen ? "page" : undefined}
          />
        ))}
        {companies === undefined && error === undefined && (
          <li>
            <span className="sr-only">Loading the sectors…</span>
            {[24, 27, 25, 14, 18, 20, 18, 30, 17, 19, 14].map((width, row) => (
              <span key={row} className="flex h-8.5 items-center gap-2.5 px-2 pointer-coarse:h-11">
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

function Group({
  name,
  className,
  children,
}: {
  name: string;
  className?: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className={cn("mt-5 first:mt-0 narrow:mt-2 narrow:border-t narrow:border-line narrow:pt-2", className)}>
      <p id={id} className="mb-1 px-2 text-micro text-ink-3 narrow:sr-only">
        {name}
      </p>
      <ul aria-labelledby={id}>{children}</ul>
    </div>
  );
}

function Row({
  href,
  icon,
  label,
  count,
  current,
}: {
  href: string;
  icon: ReactNode;
  label: string;
  count?: number;
  current: "page" | "true" | undefined;
}) {
  return (
    <li>
      <Link
        href={href}
        prefetch={false}
        aria-current={current}
        title={label} // the only name to see while the sidebar is narrow
        className="flex h-8.5 items-center gap-2.5 rounded-control px-2 text-sm transition-colors hover:bg-well aria-[current]:bg-well-deep/70 aria-[current]:font-medium narrow:justify-center pointer-coarse:h-11 pointer-coarse:text-base [&_svg]:text-ink-2 aria-[current]:[&_svg]:text-film"
      >
        {icon}
        <span className="truncate narrow:sr-only">{label}</span>
        {count !== undefined && (
          <span className="ml-auto text-micro text-ink-2 tabular-nums narrow:hidden">
            <span className="sr-only">, </span>
            {count}
            <span className="sr-only"> companies</span>
          </span>
        )}
      </Link>
    </li>
  );
}
