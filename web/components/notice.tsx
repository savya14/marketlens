import type { ReactNode } from "react";

import { MARK } from "@/components/mark";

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
    <div className="max-w-text py-6 md:py-14">
      <EmptyLens />
      <h1 className="mt-7 font-display text-title">{title}</h1>
      <div className="mt-2 space-y-3 text-ink-2">{children}</div>
      <div className="mt-6 flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}

/** Our mark on a page where there is nothing to read: the pages are pale, and the lens is empty. */
function EmptyLens() {
  return (
    <svg aria-hidden width="72" height="72" viewBox="0 0 94 94">
      <path d={MARK.pages} className="fill-film/25" />
      <circle cx="61" cy="61" r="30.5" strokeWidth="5" className="fill-none stroke-film" />
    </svg>
  );
}
