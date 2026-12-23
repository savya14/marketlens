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
  count,
  className,
  children,
}: {
  id: string;
  title: ReactNode;
  count?: number;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div className={cn("flex min-h-13 flex-wrap items-center gap-x-2.5 gap-y-1 px-4 py-2", className)}>
      <h2 id={id} className="text-lead font-medium">
        {title}
      </h2>
      {count !== undefined && (
        <span className="rounded-full bg-well px-2 text-micro/5 text-ink-2 tabular-nums">{count}</span>
      )}
      {children && <div className="ml-auto">{children}</div>}
    </div>
  );
}
