import type { ComponentProps } from "react";

import { ChevronIcon, SearchIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

/** 16 px of text on a touch screen: below that, iOS zooms into the field and the page moves. */
const FIELD =
  "h-9 w-full min-w-0 rounded-panel border border-control bg-card px-3 text-sm text-ink transition-colors hover:border-ink-2 focus-visible:-outline-offset-1 disabled:cursor-not-allowed disabled:opacity-50 pointer-coarse:h-11 pointer-coarse:text-base";

/** For a search. Its box lies behind it: when the sidebar moves, the box is stretched, and the words are not. */
export function SearchInput(props: Omit<ComponentProps<"input">, "className">) {
  return (
    <span className="relative isolate block">
      <SearchIcon className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
      <input
        className={cn(
          FIELD,
          "peer relative border-transparent bg-transparent pl-9 text-ellipsis placeholder:text-ink-3 hover:border-transparent",
        )}
        {...props}
      />
      <span
        aria-hidden
        className="absolute inset-0 -z-10 rounded-panel border border-control bg-card transition-colors peer-hover:border-ink-2 peer-disabled:opacity-50"
      />
    </span>
  );
}

/** The browser's own select, because it needs no package and is at its best on a phone. */
export function NativeSelect({ className, ...props }: ComponentProps<"select">) {
  return (
    <span className={cn("relative block", className)}>
      <select className={cn(FIELD, "appearance-none truncate pr-9")} {...props} />
      <ChevronIcon className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-ink-2" />
    </span>
  );
}
