import Link from "next/link";
import type { ReactNode } from "react";

import { ChevronIcon } from "@/components/icons";

/** A few things below each other in a panel, each leading to its page. */
export function RowList({ children }: { children: ReactNode }) {
  return <ul className="border-t border-line">{children}</ul>;
}

/** What it is in a small tile, its name over one line about it, and at the right its value. */
export function ListRow({
  tile,
  ticker,
  title,
  about,
  href,
  name,
  children,
}: {
  tile: string;
  /** Whose it is: the name moves to the title of the page that it leads to. */
  ticker: string;
  title: string;
  about: ReactNode;
  href: string;
  /** Its name for a screen reader, where the title does not say enough. */
  name?: string;
  children: ReactNode;
}) {
  return (
    <li className="relative flex items-center gap-3.5 border-line px-4 py-3 transition-colors not-first:border-t hover:bg-band has-[>div>a:active]:bg-film-soft">
      <span
        aria-hidden
        className="grid size-8.5 shrink-0 place-items-center rounded-control border border-line bg-band font-mono text-tag font-bold text-ink-2"
      >
        {tile}
      </span>
      <div className="min-w-0 flex-1">
        {/* The link is as large as the row; a value in it has its own. */}
        <Link
          href={href}
          prefetch={false}
          aria-label={name}
          className="block truncate text-caption/5 font-medium outline-none after:absolute after:inset-0 focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-(--focus)"
        >
          <span data-name={ticker}>{title}</span>
        </Link>
        <p className="mt-0.75 truncate font-mono text-micro/4.5 text-ink-3">{about}</p>
      </div>
      <div className="relative z-1 text-micro text-ink-3">{children}</div>
      <ChevronIcon className="size-4 -rotate-90 text-ink-3" />
    </li>
  );
}
