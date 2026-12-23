import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * A place for something that the browser is still fetching. It has the measures of what will be there,
 * so nothing moves when it comes.
 */
export function Skeleton({ className, ...props }: ComponentProps<"span">) {
  return (
    <span
      aria-hidden
      className={cn("block animate-wait rounded-[3px] bg-line", className)}
      {...props}
    />
  );
}
