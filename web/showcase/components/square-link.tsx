import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowIcon, OutIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

/** The one link that a part of the start page leads to: a button with its arrow in a square of its own. */
export function SquareLink({
  href,
  children,
  className,
}: {
  href: string;
  children: ReactNode;
  className?: string;
}) {
  const look = cn(
    "group inline-flex h-10 items-center gap-3 rounded-panel bg-card pr-1.5 pl-3.5 text-sm font-medium whitespace-nowrap shadow-card transition-colors hover:bg-well pointer-coarse:h-11",
    className,
  );
  const square =
    "grid size-7 place-items-center rounded-control bg-well transition-colors group-hover:bg-well-deep";
  return /^[/#]/.test(href) ? (
    <Link href={href} prefetch={false} className={look}>
      {children}
      <span className={square}>
        <ArrowIcon />
      </span>
    </Link>
  ) : (
    <a href={href} target="_blank" rel="noreferrer" className={look}>
      {children}
      <span className={square}>
        <OutIcon />
      </span>
    </a>
  );
}
