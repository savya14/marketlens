import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** How every page begins: what it is, one sentence about it, and at the right what can be done with all of it. */
export function PageHead({
  title,
  id,
  above,
  actions,
  className,
  children,
}: {
  title: ReactNode;
  id?: string;
  /** Where the page belongs to, over its title. */
  above?: ReactNode;
  actions?: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <header className={cn("mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3", className)}>
      <div className="min-w-0">
        {above}
        <h1 id={id} className="font-display text-title">
          {title}
        </h1>
        {children && <p className="mt-1 max-w-text text-ink-2">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
