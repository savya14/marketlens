import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const FIELD =
  "h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(FIELD, "placeholder:text-muted-foreground", className)} {...props} />;
}

/** The browser's own select: it needs no package and works on a phone. */
export function NativeSelect({ className, ...props }: ComponentProps<"select">) {
  return <select className={cn(FIELD, className)} {...props} />;
}
