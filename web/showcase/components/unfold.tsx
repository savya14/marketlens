"use client"; // It opens and closes.

import { useId, useState, type ReactNode } from "react";

import { ChevronIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

/** A few sentences that come out of a card. Without JavaScript they are there from the start. */
export function Unfold({
  title,
  of,
  children,
}: {
  title: string;
  /** What it belongs to, for a reader who hears many of these buttons. */
  of: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <div
        id={id}
        className={cn(
          "grid transition-[grid-template-rows] duration-(--slide) ease-lens noscript:grid-rows-[1fr]",
          open ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
        )}
      >
        <div
          className={cn(
            "min-h-0 overflow-hidden transition-[visibility] duration-(--slide) noscript:visible",
            !open && "invisible",
          )}
        >
          <div className="my-1.5 rounded-panel border border-line px-3 py-2.5">
            <p className="text-caption font-semibold">{title}</p>
            <div className="mt-1 text-sm text-ink-2">{children}</div>
          </div>
        </div>
      </div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="flex h-8 w-full items-center justify-center gap-1 rounded-control text-caption text-ink-3 transition-colors hover:text-ink pointer-coarse:h-11 noscript:hidden"
      >
        <span className="sr-only">{of}: </span>
        {open ? "Close" : `See ${title.charAt(0).toLowerCase()}${title.slice(1)}`}
        <ChevronIcon className={cn("size-3.5 transition-transform duration-(--slide) ease-lens", open && "-scale-y-100")} />
      </button>
    </>
  );
}
