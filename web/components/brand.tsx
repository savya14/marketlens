import Link from "next/link";
import type { ReactNode } from "react";

import { Mark } from "@/components/mark";
import { cn } from "@/lib/utils";

/**
 * The mark and the name, as the way to the first page. The name is in small letters, as in the large one at the end
 * of the showcase. `inverted` is for the film.
 */
export function Brand({
  inverted,
  className,
  markClassName,
  children = "marketlens",
}: {
  inverted?: boolean;
  className?: string;
  markClassName?: string;
  /** The name, where it is not always seen. */
  children?: ReactNode;
}) {
  return (
    <Link
      href="/"
      prefetch={false}
      className={cn("flex h-11 items-center gap-2.5 text-heading font-semibold tracking-[-0.01em]", className)}
    >
      <Mark inverted={inverted} className={markClassName} />
      {children}
    </Link>
  );
}
