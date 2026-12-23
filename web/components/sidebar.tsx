"use client"; // The drawer opens and closes, and the width of the sidebar is the visitor's choice.

import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { CloseIcon, MenuIcon, SidebarIcon } from "@/components/icons";
import { Mark } from "@/components/mark";
import { NavLinks, type Place } from "@/components/nav-links";
import { ThemeSwitch } from "@/components/theme";
import { iconButton } from "@/components/ui/button";
import { setSidebar, SIDEBAR_SCRIPT, sidebarIsNarrow } from "@/lib/sidebar";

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
      onClick={() => {
        const root = document.documentElement;
        setSidebar(root, root.dataset.sidebar === undefined);
      }}
      className={iconButton(className)}
    >
      <SidebarIcon />
      <span className="sr-only narrow:hidden">Make the sidebar narrow</span>
      <span className="sr-only hidden narrow:inline">Show the whole sidebar</span>
    </button>
  );
}

/** The sidebar of a small screen: a button, and a drawer that it opens. */
export function Drawer({ places, className }: { places: Place[]; className?: string }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const close = () => dialogRef.current?.close(); // the browser puts the focus back on the button

  useEffect(() => {
    if (!open) return;
    // A window that becomes wide has the sidebar itself.
    const wide = window.matchMedia("(width >= 64rem)");
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, [open]);

  return (
    <>
      <button
        type="button"
        aria-label="Menu"
        aria-haspopup="dialog"
        onClick={() => {
          setOpen(true);
          dialogRef.current?.showModal();
        }}
        className={iconButton(className)}
      >
        <MenuIcon />
      </button>
      <dialog
        ref={dialogRef}
        aria-label="Menu"
        onClose={() => setOpen(false)}
        onClick={(event) => {
          // A click beside the drawer, or on one of its links.
          const target = event.target as HTMLElement;
          if (target === event.currentTarget || target.closest("a")) close();
        }}
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] overflow-y-auto overscroll-contain border-r border-line bg-band p-0 text-ink shadow-float transition-transform duration-300 ease-lens backdrop:bg-scrim starting:-translate-x-full"
      >
        {open && (
          <div className="px-3 pb-8">
            <div className="mb-2 flex h-(--bar) items-center">
              <Mark className="mr-auto ml-1" />
              <ThemeSwitch />
              <button type="button" aria-label="Close" onClick={close} className={iconButton()}>
                <CloseIcon />
              </button>
            </div>
            <NavLinks places={places} />
          </div>
        )}
      </dialog>
    </>
  );
}
