import type { ReactNode } from "react";

/** In place of a page: what happened, and what the visitor can do next. */
export function Notice({
  title,
  children,
  actions,
}: {
  title: string;
  children: ReactNode;
  actions: ReactNode;
}) {
  return (
    <div className="max-w-text py-10 md:py-20">
      <h1 className="text-title font-semibold">{title}</h1>
      <div className="mt-3 space-y-3 text-ink-2">{children}</div>
      <div className="mt-8 flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}
