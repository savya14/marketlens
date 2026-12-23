import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * shadcn/ui's table with our hairlines. The frame scrolls sideways, never the page, and the first column
 * stays (`FIXED`). Borders are separate, because a collapsed one stays behind when a cell is fixed. The
 * padding keeps a link that gets the focus out of that column and out of the shade at the right.
 * `frameClassName` is for the frame.
 */
export function Table({
  className,
  frameClassName,
  ...props
}: ComponentProps<"table"> & { frameClassName?: string }) {
  return (
    <div
      data-slot="table-container"
      className={cn(
        "more-aside relative w-full scroll-pr-4 scroll-pl-35 overflow-x-auto sm:scroll-pl-39",
        frameClassName,
      )}
    >
      <table
        data-slot="table"
        className={cn("w-full border-separate border-spacing-0 text-sm", className)}
        {...props}
      />
    </div>
  );
}

/** For the first cell of every row in a table that can be wider than its frame. Its text may wrap. */
export const FIXED =
  "sticky left-0 z-10 min-w-32 bg-bg whitespace-normal max-md:border-r sm:min-w-36";

export function TableHeader(props: ComponentProps<"thead">) {
  return <thead data-slot="table-header" {...props} />;
}

export function TableBody(props: ComponentProps<"tbody">) {
  return <tbody data-slot="table-body" {...props} />;
}

export function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return <tr data-slot="table-row" className={cn("*:border-b", className)} {...props} />;
}

/** `numeric`: digits stand below each other, and there is room at the right for the marks of a value. */
type Numeric = { numeric?: boolean };
const NUMERIC = "pr-5 text-right tabular-nums";

export function TableHead({ className, numeric, ...props }: ComponentProps<"th"> & Numeric) {
  return (
    <th
      data-slot="table-head"
      className={cn(
        "px-3 py-2 text-left align-bottom font-medium whitespace-nowrap text-ink",
        numeric && NUMERIC,
        className,
      )}
      {...props}
    />
  );
}

export function TableCell({ className, numeric, ...props }: ComponentProps<"td"> & Numeric) {
  return (
    <td
      data-slot="table-cell"
      className={cn("px-3 py-2 align-baseline whitespace-nowrap", numeric && NUMERIC, className)}
      {...props}
    />
  );
}
