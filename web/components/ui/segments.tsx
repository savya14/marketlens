import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

const FRAME =
  "inline-flex h-9 items-center rounded-panel border border-control bg-card px-0.75 text-sm font-medium pointer-coarse:h-11";
/**
 * What is hit is as high as the frame: 44 px on a touch screen.
 * The chosen one is `aria-current` in a row of links and `aria-pressed` in a row of buttons.
 */
const SEGMENT =
  "relative inline-flex h-[calc(100%-6px)] items-center rounded-[7px] px-3 whitespace-nowrap text-ink-2 transition-colors hover:text-ink aria-pressed:bg-film-soft aria-pressed:text-film aria-[current=page]:bg-film-soft aria-[current=page]:text-film after:absolute after:inset-x-0 after:-inset-y-1";

/** A few views of the same thing, each with its own address. */
export function LinkSegments({
  label,
  options,
  className,
}: {
  label: string;
  options: { href: string; text: ReactNode; current: boolean }[];
  className?: string;
}) {
  return (
    <nav aria-label={label} className={cn(FRAME, className)}>
      {options.map(({ href, text, current }) => (
        <Link
          key={href}
          href={href}
          prefetch={false}
          scroll={false}
          aria-current={current ? "page" : undefined}
          className={SEGMENT}
        >
          {text}
        </Link>
      ))}
    </nav>
  );
}

/** The same for a view that only this visitor has at the moment. */
export function ButtonSegments<T extends string>({
  label,
  options,
  chosen,
  onChoose,
  className,
}: {
  label: string;
  options: Record<T, string>;
  chosen: T;
  onChoose: (option: T) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn(FRAME, className)}>
      {(Object.keys(options) as T[]).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === chosen}
          onClick={() => onChoose(option)}
          className={SEGMENT}
        >
          {options[option]}
        </button>
      ))}
    </div>
  );
}
