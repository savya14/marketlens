import type { ComponentProps, ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A part of a page in its own frame (`panel` in globals.css). */
export function Panel({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("panel", className)} {...props} />;
}

/** The name of a panel, how many things are in it, and at the right what can be done with them. */
export function PanelHead({
  id,
  title,
  level: Heading = "h2",
  count,
  className,
  children,
}: {
  id?: string;
  title: ReactNode;
  /** Its place among the headings of the page. */
  level?: "h2" | "h3";
  count?: number;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div className={cn("flex min-h-13 flex-wrap items-center gap-x-2.5 gap-y-1 px-4 py-2", className)}>
      <Heading id={id} className="text-[0.9375rem]/[1.5] font-medium">
        {title}
      </Heading>
      {count !== undefined && (
        <span className="rounded-full bg-well px-2 text-micro/5 text-ink-2 tabular-nums">{count}</span>
      )}
      {children && <div className="ml-auto">{children}</div>}
    </div>
  );
}
