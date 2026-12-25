import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A part of the start page: a hairline above it, its ground, and the same room at the sides everywhere. */
export function Section({
  id,
  onBand = false,
  tall,
  children,
  className,
}: {
  id: string;
  /** The grey ground; the parts alternate. */
  onBand?: boolean;
  /**
   * Classes that say how tall it is, for a part that is drawn only when it comes near. A wrong height moves
   * the page under a reader who scrolls up, so only a part whose height is known at every width has them.
   */
  tall?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={cn("border-t border-line", onBand && "bg-band", tall && ["drawn-late", tall], className)}
    >
      <div className="mx-auto max-w-show px-(--gutter) py-13 sm:py-18 lg:pt-26 lg:pb-24">{children}</div>
    </section>
  );
}

/** Its headline, broken into short lines, and a sentence below. */
export function SectionHead({
  id,
  lines,
  children,
  className,
}: {
  id: string;
  lines: string[];
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <h2 id={`${id}-title`} className="font-display text-section [word-spacing:var(--word-space-head)]">
        {lines.map((line) => (
          <span key={line} className="block">
            {line}{" "}
          </span>
        ))}
      </h2>
      {children && (
        <p className="mt-5 max-w-[60ch] text-lead text-pretty text-ink-2 lg:mt-6">{children}</p>
      )}
    </div>
  );
}
