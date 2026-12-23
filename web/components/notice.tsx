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
    <div className="max-w-text py-6 md:py-14">
      <EmptyLens />
      <h1 className="mt-7 font-display text-title">{title}</h1>
      <div className="mt-2 space-y-3 text-ink-2">{children}</div>
      <div className="mt-6 flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}

/** Our mark on a page where there is nothing to read: the lines go around the lens, and none is in it. */
function EmptyLens() {
  return (
    <svg aria-hidden width="168" height="72" viewBox="0 0 168 72" fill="none">
      <g strokeWidth="4" className="stroke-line">
        <path d="M0 10h168M0 26h52m64 0h52M0 42h52m64 0h52M0 58h168" />
      </g>
      <rect x="58" y="2" width="52" height="68" rx="13" strokeWidth="8" className="fill-bg stroke-bg" />
      <rect x="59" y="9" width="50" height="50" rx="11" strokeWidth="3" className="fill-bg stroke-film" />
    </svg>
  );
}
