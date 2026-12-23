import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A part of the start page: one thing to say in large type, a sentence beside it, and what shows it. */
export function Section({
  id,
  title,
  lead,
  children,
  className,
}: {
  id: string;
  title: string;
  lead?: ReactNode;
  children: ReactNode;
  /** The ground, if it is not that of the page. */
  className?: string;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={cn("scroll-mt-4 py-18 lg:py-32", className)}
    >
      <div className="mx-auto max-w-show px-4 sm:px-6 lg:px-8">
        <div className="grid gap-x-12 gap-y-5 lg:grid-cols-12 lg:items-end">
          <h2 id={`${id}-title`} className="text-section font-semibold lg:col-span-7">
            {title}
          </h2>
          {lead && <p className="max-w-text text-lead text-ink-2 lg:col-span-5 lg:pb-1">{lead}</p>}
        </div>
        {children}
      </div>
    </section>
  );
}
