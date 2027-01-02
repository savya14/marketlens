"use client"; // The drawer opens and closes, and the width of the sidebar is the visitor's choice.

import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { Listed } from "@/components/company-picker";
import { CloseIcon, MenuIcon, SidebarIcon } from "@/components/icons";
import { Mark } from "@/components/mark";
import { NavLinks, type Places } from "@/components/nav-links";
import { ThemeSwitch } from "@/components/theme";
import { iconButton } from "@/components/ui/button";
import { glideBeside } from "@/lib/beside";
import { slideIn, slideOut } from "@/lib/motion";
import { setSidebar, SIDEBAR_SCRIPT, sidebarIsNarrow } from "@/lib/sidebar";
import { cn } from "@/lib/utils";

/** In <head>, beside the script of the theme: see SIDEBAR_SCRIPT. */
export function SidebarScript() {
  return <script dangerouslySetInnerHTML={{ __html: SIDEBAR_SCRIPT }} />;
}

/** The server does not know the choice, so both names are in the page and CSS shows one of them. */
export function SidebarSwitch({ className }: { className?: string }) {
  // Next.js builds the page for an unknown company in the browser, where the script never runs.
  useLayoutEffect(() => {
    if (sidebarIsNarrow()) setSidebar(document.documentElement, true);
  }, []);
  return (
    <button
      type="button"
      onClick={({ currentTarget }) => {
        const root = document.documentElement;
        const change = () => setSidebar(root, root.dataset.sidebar === undefined);
        const side = currentTarget.closest("header");
        if (side) glideBeside(side, change);
        else change();
      }}
      className={iconButton(className)}
    >
      <SidebarIcon />
      <span className="sr-only narrow:hidden">Make the sidebar narrow</span>
      <span className="sr-only hidden narrow:inline">Show the whole sidebar</span>
    </button>
  );
}

/** The sidebar of a small screen: a button, and a drawer that it opens. It comes from the side of its button. */
export function Drawer({
  places,
  companies,
  side = "left",
  className,
}: {
  places: Places;
  companies?: Listed[];
  side?: "left" | "right";
  className?: string;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const away = side === "left" ? "-100%" : "100%";

  function show() {
    const dialog = dialogRef.current;
    if (!dialog || dialog.open) return;
    setOpen(true);
    dialog.showModal();
    slideIn(dialog, away);
  }
  const close = () => dialogRef.current && slideOut(dialogRef.current, away); // the focus goes back to the button

  useEffect(() => {
    if (!open) return;
    // A window that becomes wide has the sidebar itself.
    const wide = window.matchMedia("(width >= 64rem)");
    const end = () => dialogRef.current?.close();
    wide.addEventListener("change", end);
    return () => wide.removeEventListener("change", end);
  }, [open]);

  return (
    <>
      <button
        type="button"
        aria-label="Menu"
        aria-haspopup="dialog"
        title="Menu"
        onClick={show}
        className={iconButton(className)}
      >
        <MenuIcon />
      </button>
      <dialog
        ref={dialogRef}
        aria-label="Menu"
        onClose={() => setOpen(false)}
        onCancel={(event) => {
          event.preventDefault();
          close();
        }}
        onClick={(event) => {
          // A click beside the drawer, or on one of its links.
          const target = event.target as HTMLElement;
          if (target === event.currentTarget || target.closest("a")) close();
        }}
        className={cn(
          "m-0 h-dvh max-h-none w-72 max-w-[85vw] overflow-y-auto overscroll-contain border-line bg-band p-0 text-ink shadow-float backdrop:bg-scrim",
          side === "left" ? "border-r" : "left-auto border-l",
        )}
      >
        {open && (
          <div className="px-3 pb-8">
            <div className="mb-2 flex h-(--bar) items-center">
              <Mark className="mr-auto ml-1" />
              <ThemeSwitch />
              <button type="button" aria-label="Close" title="Close" onClick={close} className={iconButton()}>
                <CloseIcon />
              </button>
            </div>
            <NavLinks places={places} companies={companies} />
          </div>
        )}
      </dialog>
    </>
  );
}
