import Link from "next/link";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const STYLE = "underline decoration-muted-foreground/50 underline-offset-4 hover:decoration-current";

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
