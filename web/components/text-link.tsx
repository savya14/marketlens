import Link from "next/link";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const STYLE =
  "text-film underline decoration-film/35 decoration-1 underline-offset-3 transition-colors hover:decoration-film";

/**
 * A link to one of our pages. Never prefetched: a list of 50 companies would make the server render,
 * and ask the API for, pages that nobody opens.
 */
export function TextLink({ className, ...props }: ComponentProps<typeof Link>) {
  return <Link prefetch={false} className={cn(STYLE, className)} {...props} />;
}

/** A link to sec.gov, in a new tab. */
export function SecLink({ className, ...props }: ComponentProps<"a">) {
  return <a target="_blank" rel="noreferrer" className={cn(STYLE, className)} {...props} />;
}
