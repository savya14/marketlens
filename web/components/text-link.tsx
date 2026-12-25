import Link from "next/link";
import type { ComponentProps } from "react";

import { ArrowIcon, OutIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

const STYLE =
  "text-film underline decoration-film/35 decoration-1 underline-offset-3 transition-colors hover:decoration-film";

/** For a small link in a table: it can be hit in the whole height of its row. */
export const ROOMY = "relative after:absolute after:-inset-x-2 after:-inset-y-2.5";
/** For a link that stands alone: a finger has 44 px for it, whatever the size of its words. */
export const ALONE =
  "relative after:absolute after:-inset-x-2 after:top-1/2 after:h-6 after:-translate-y-1/2 pointer-coarse:after:h-11";

/**
 * A link to one of our pages. Never prefetched: a list of 50 companies would make the server render,
 * and ask the API for, pages that nobody opens.
 */
export function TextLink({ className, ...props }: ComponentProps<typeof Link>) {
  return <Link prefetch={false} className={cn(STYLE, className)} {...props} />;
}

/** From a part of something to all of it. */
export function MoreLink({ className, children, ...props }: ComponentProps<typeof Link>) {
  return (
    <Link
      prefetch={false}
      className={cn(
        "group inline-flex items-center gap-1.5 text-caption text-ink-2 transition-colors hover:text-ink",
        ALONE,
        className,
      )}
      {...props}
    >
      {children}
      <ArrowIcon className="transition-transform ease-lens group-hover:translate-x-0.5" />
    </Link>
  );
}

/** A link to another site, mostly sec.gov, in a new tab. The arrow stays with the last word. */
export function SecLink({ className, children, ...props }: ComponentProps<"a">) {
  return (
    <a target="_blank" rel="noreferrer" className={cn(STYLE, className)} {...props}>
      {children}
      <span className="whitespace-nowrap">
        {"\u2060"}
        <OutIcon className="ml-0.5 inline-block size-[0.85em] align-[-0.08em]" />
      </span>
    </a>
  );
}
