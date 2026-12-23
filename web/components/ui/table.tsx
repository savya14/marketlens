import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * shadcn/ui's table with our hairlines. The frame scrolls sideways, never the page. `frame` styles it,
 * for a table with a fixed header that needs a height.
 */
export function Table({ className, frame, ...props }: ComponentProps<"table"> & { frame?: string }) {
  return (
    <div data-slot="table-container" className={cn("relative w-full overflow-x-auto", frame)}>
      <table data-slot="table" className={cn("w-full text-sm", className)} {...props} />
    </div>
  );
}

export function TableHeader(props: ComponentProps<"thead">) {
  return <thead data-slot="table-header" {...props} />;
}

export function TableBody(props: ComponentProps<"tbody">) {
  return <tbody data-slot="table-body" {...props} />;
}

export function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return <tr data-slot="table-row" className={cn("border-b border-line", className)} {...props} />;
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
