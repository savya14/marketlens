"use client"; // It opens and closes the list of sections on a small screen.

import { type ReactNode, useRef } from "react";

import { ChevronIcon, CloseIcon } from "@/components/icons";
import { buttonStyle, iconButton } from "@/components/ui/button";
import { slideIn, slideOut } from "@/lib/motion";

/** Where it comes from. */
const BELOW = "0, 100%";

/** The sections of a filing as a sheet from the bottom of the screen, near the thumb. */
export function SectionSheet({ current, children }: { current: string; children: ReactNode }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const close = () => dialogRef.current && slideOut(dialogRef.current, BELOW);
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={`Sections, now ${current}`}
        onClick={() => {
          dialogRef.current?.showModal();
          if (dialogRef.current) slideIn(dialogRef.current, BELOW);
        }}
        className={buttonStyle({}, "gap-1 pr-2 @2xl/main:hidden noscript:hidden pointer-coarse:pr-2.5")}
      >
        <span className="max-w-28 truncate">{current}</span>
        <ChevronIcon />
      </button>
      <dialog
        ref={dialogRef}
        aria-label="Sections"
        onCancel={(event) => {
          event.preventDefault();
          close();
        }}
        onClick={(event) => {
          // A click beside the sheet, or on one of its links.
          const target = event.target as HTMLElement;
          if (target === event.currentTarget || target.closest("a")) close();
        }}
        className="mx-0 mt-auto mb-0 max-h-[80dvh] w-full max-w-none overflow-y-auto overscroll-contain rounded-t-panel border-t border-line bg-bg p-0 text-ink shadow-float backdrop:bg-scrim"
      >
        <div className="pt-3 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
          <div className="mb-2 flex items-center justify-between px-4">
            <h2 className="text-lead font-medium">Sections</h2>
            <button
              type="button"
              aria-label="Close"
              title="Close"
              onClick={close}
              className={iconButton("-mr-2")}
            >
              <CloseIcon />
            </button>
          </div>
          {children}
        </div>
      </dialog>
    </>
  );
}
