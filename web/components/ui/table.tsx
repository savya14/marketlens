import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * shadcn/ui's table with our hairlines, for a panel. Its frame scrolls sideways, never the page, and the first column
 * stays (`FIXED`). Borders are separate, because a collapsed one stays behind when a cell is fixed. The padding keeps
 * a link that gets the focus out of that column and out of the shade at the right. `frameClassName` is for the frame.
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
        "more-aside relative w-full scroll-pr-4 scroll-pl-36 overflow-x-auto @2xl/main:scroll-pl-56",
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
  "sticky left-0 z-10 w-36 min-w-36 border-r bg-bg whitespace-normal @2xl/main:w-56 @2xl/main:min-w-56";

export function TableHeader(props: ComponentProps<"thead">) {
  return <thead data-slot="table-header" {...props} />;
}

export function TableBody(props: ComponentProps<"tbody">) {
  return <tbody data-slot="table-body" {...props} />;
}

/** The line is in the cells, and once more in the row: while the page moves, the cells come apart. */
export function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return <tr data-slot="table-row" className={cn("row-line *:border-b", className)} {...props} />;
}

/** `numeric`: digits stand below each other, and there is room at the right for the marks of a value. */
type Numeric = { numeric?: boolean };
const NUMERIC = "pr-6 text-right tabular-nums";

export function TableHead({ className, numeric, ...props }: ComponentProps<"th"> & Numeric) {
  return (
    <th
      data-slot="table-head"
      className={cn(
        "px-4 py-2.5 text-left align-middle text-caption font-medium whitespace-nowrap text-ink-2",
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
      className={cn("px-4 py-2.5 align-baseline whitespace-nowrap", numeric && NUMERIC, className)}
      {...props}
    />
  );
}
