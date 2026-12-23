import Link from "next/link";
import type { ReactNode } from "react";

import { Ticker } from "@/components/ui/tag";
import { cn } from "@/lib/utils";

/** For the cell of a table with a `CompanyLink`, which takes all of its room. */
export const COMPANY_CELL =
  "relative py-2.5 pr-1 pl-4 @xl/main:pr-4 align-middle text-sm font-normal whitespace-normal transition-colors hover:bg-band";

/** Who it is: the ticker, the name and one more line. All of the cell around it leads to the company. */
export function CompanyLink({
  ticker,
  name,
  children,
  /** For the second line, on a page where it is not always there. */
  secondLine,
}: {
  ticker: string;
  name: string | null;
  children?: ReactNode;
  secondLine?: string;
}) {
  return (
    <span className="flex items-center gap-3">
      <Link
        href={`/companies/${ticker}`}
        prefetch={false}
        className="flex after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-film"
      >
        <Ticker>{ticker}</Ticker>
      </Link>
      <span className="min-w-0">
        <span className="line-clamp-2 font-medium break-words text-ink @4xl/main:line-clamp-1 @4xl/main:break-all">
          {name ?? "—"}
        </span>
        {children !== undefined && (
          <span className={cn("block truncate text-caption text-ink-3", secondLine)}>{children}</span>
        )}
      </span>
    </span>
  );
}
