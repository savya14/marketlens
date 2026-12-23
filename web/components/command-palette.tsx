"use client"; // It listens to the keyboard, and asks for the companies when it is first opened.

import Link from "next/link";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";

import type { Listed } from "@/components/company-picker";
import { Failure } from "@/components/failure";
import { CloseIcon, SearchIcon } from "@/components/icons";
import { Skeleton } from "@/components/skeleton";
import { iconButton } from "@/components/ui/button";
import { loadCompanies, useCompanies } from "@/lib/companies";
import { bestFirst, nextRow } from "@/lib/search";
import { asksForSearch, setSlash, slashIsOn } from "@/lib/shortcuts";
import { cn } from "@/lib/utils";

/** What a company has: "Overview" at "/companies/TICKER". The first one is where Enter leads. */
export type View = { label: string; href: string };

/** What a button for the search sends. */
const OPEN = "marketlens:search";
const CHIP =
  "flex h-7 items-center rounded-control px-2 text-caption font-medium text-ink-2 transition-colors hover:bg-film hover:text-on-film pointer-coarse:h-11 pointer-coarse:px-3";

const never = () => () => {};
const isApple = () => /mac|iphone|ipad/i.test(navigator.platform);

/**
 * A button for the search. A page can have several, and one search: the button only says that it is wanted. `row` is
 * for the sidebar, `field` for a bar with room, `icon` for one without.
 */
export function SearchButton({ look, className }: { look: "row" | "field" | "icon"; className?: string }) {
  const apple = useSyncExternalStore(never, isApple, () => undefined);
  return (
    <button
      type="button"
      onClick={() => document.dispatchEvent(new Event(OPEN))}
      aria-haspopup="dialog"
      aria-keyshortcuts="Meta+K Control+K"
      className={cn("noscript:hidden", look === "icon" ? iconButton() : BUTTON[look], className)}
    >
      <SearchIcon className="text-ink-2" />
      <span className={cn("truncate narrow:sr-only", look === "icon" && "sr-only")}>Find a company</span>
      {look !== "icon" && (
        <kbd
          aria-hidden
          className="ml-auto rounded-[5px] border border-line bg-card px-1.5 font-sans text-micro/5 whitespace-nowrap text-ink-2 narrow:hidden pointer-coarse:hidden"
        >
          {apple === false ? "Ctrl K" : "⌘K"}
        </kbd>
      )}
    </button>
  );
}

const BUTTON = {
  row: "flex h-8.5 w-full items-center gap-2.5 rounded-control px-2 text-left text-sm transition-colors hover:bg-well narrow:justify-center pointer-coarse:h-11",
  field:
    "flex h-9 w-full max-w-72 min-w-0 items-center gap-2 rounded-panel border border-control bg-card pr-1.5 pl-3 text-left text-sm text-ink-2 transition-colors hover:border-ink-2 hover:text-ink pointer-coarse:h-11 pointer-coarse:pr-3",
};

/**
 * The search of every page: a dialog with a field over a grid of companies and their views. The focus stays in the
 * field; the arrow keys move through the grid (the pattern "combobox with a grid popup" of ARIA). The showcase has
 * no API, so it gives its companies here.
 */
export function CommandPalette({ views, companies }: { views: View[]; companies?: Listed[] }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  // The content is made anew each time, so it begins with an empty field.
  const [openings, setOpenings] = useState(0);
  const [open, setOpen] = useState(false);
  const shared = useCompanies();

  function show() {
    if (dialogRef.current?.open) return;
    setOpenings(openings + 1);
    setOpen(true);
    dialogRef.current?.showModal();
    if (companies === undefined) void loadCompanies();
  }

  const close = () => dialogRef.current?.close(); // the browser puts the focus back where it was

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!asksForSearch(event, slashIsOn())) return;
      event.preventDefault();
      if (dialogRef.current?.open) close();
      else show();
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener(OPEN, show);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener(OPEN, show);
    };
  });

  return (
    <dialog
      ref={dialogRef}
      aria-label="Find a company"
      onClose={() => setOpen(false)}
      onClick={(event) => event.target === event.currentTarget && close()}
      className="mx-auto mt-2 mb-auto w-160 max-w-[calc(100vw-1rem)] rounded-window border border-line bg-card p-0 text-ink shadow-float backdrop:bg-scrim sm:mt-[12vh]"
    >
      {open && (
        <Finder
          key={openings}
          companies={companies ?? shared.companies}
          error={companies ? undefined : shared.error}
          retry={loadCompanies}
          views={views}
          close={close}
        />
      )}
    </dialog>
  );
}

function Finder({
  companies,
  error,
  retry,
  views,
  close,
}: {
  companies: Listed[] | undefined;
  error: unknown;
  retry: () => void;
  views: View[];
  close: () => void;
}) {
  const id = useId();
  const [text, setText] = useState("");
  /** The row, and which view in it. A letter makes the first company the chosen one. */
  const [active, setActive] = useState({ row: -1, view: 0 });
  const inputRef = useRef<HTMLInputElement>(null);
  const found = bestFirst(companies ?? [], text);
  const cell = (row: number, view: number) => `${id}-${row}-${view}`;

  useEffect(() => inputRef.current?.focus(), []);

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    const { selectionStart, value } = event.currentTarget;
    const atEnd = selectionStart === value.length;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const row = nextRow(active.row, event.key, found.length);
      setActive({ row, view: active.view });
      document.getElementById(cell(row, 0))?.parentElement?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "ArrowRight" && active.row >= 0 && atEnd) {
      // Only at the end of the text: before it, the arrow moves the cursor.
      event.preventDefault();
      setActive({ ...active, view: Math.min(active.view + 1, views.length - 1) });
    } else if (event.key === "ArrowLeft" && active.view > 0) {
      event.preventDefault();
      setActive({ ...active, view: active.view - 1 });
    } else if (event.key === "Enter") {
      event.preventDefault();
      document.getElementById(cell(active.row, active.view))?.querySelector("a")?.click();
    }
  }

  return (
    <>
      <div className="relative border-b border-line">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-3" />
        <input
          ref={inputRef}
          role="combobox"
          aria-label="Ticker or name"
          aria-autocomplete="list"
          aria-haspopup="grid"
          aria-expanded={found.length > 0}
          aria-controls={`${id}-grid`}
          aria-activedescendant={found[active.row] ? cell(active.row, active.view) : undefined}
          autoComplete="off"
          spellCheck={false}
          placeholder="Ticker or name"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setActive({ row: event.target.value.trim() === "" ? -1 : 0, view: 0 });
          }}
          onKeyDown={onKeyDown}
          className="h-14 w-full bg-transparent pr-14 pl-12 text-base outline-none placeholder:text-ink-3"
        />
        <button
          type="button"
          aria-label="Close"
          onClick={close}
          className={iconButton("absolute top-1/2 right-2 -translate-y-1/2")}
        >
          <CloseIcon />
        </button>
      </div>

      {/* The arrow keys go through it from the field, so it is no stop for the Tab key. */}
      <div tabIndex={-1} className="max-h-[min(26rem,60dvh)] overflow-y-auto overscroll-contain p-1.5 outline-none">
        {error !== undefined && <Failure error={error} retry={retry} className="m-3" />}
        {companies === undefined && error === undefined && (
          <>
            <span className="sr-only">Loading the companies…</span>
            {Array.from({ length: 8 }, (_, row) => (
              <Skeleton key={row} className="m-2.5 h-5" />
            ))}
          </>
        )}
        <div role="grid" id={`${id}-grid`} aria-label="Companies">
          {found.map(({ ticker, name }, row) => {
            const chosen = row === active.row;
            return (
              <div
                key={ticker}
                role="row"
                aria-selected={chosen}
                // The field keeps the focus, so typing goes on after a look with the mouse.
                onPointerDown={(event) => event.preventDefault()}
                onPointerMove={() => !chosen && setActive({ row, view: 0 })}
                className="group relative flex h-10 items-center gap-1 rounded-control pr-1.5 text-sm aria-selected:bg-film-soft pointer-coarse:h-13"
              >
                {views.map(({ label, href }, view) => (
                  <div
                    key={label}
                    role="gridcell"
                    id={cell(row, view)}
                    className={cn(view === 0 && "flex h-full min-w-0 flex-1 items-center")}
                  >
                    <Link
                      href={href.replace("TICKER", ticker)}
                      prefetch={false}
                      tabIndex={-1}
                      aria-label={`${ticker}${name ? `, ${name}` : ""}: ${label}`}
                      onClick={(event) => {
                        // With a key held down it opens elsewhere, and the search stays.
                        if (!event.metaKey && !event.ctrlKey && !event.shiftKey) close();
                      }}
                      className={cn(
                        view === 0
                          ? "flex h-full min-w-0 flex-1 items-center gap-3 pl-2.5"
                          : cn(CHIP, "opacity-0 group-aria-selected:opacity-100 pointer-coarse:opacity-100"),
                        view > 0 && chosen && view === active.view && "bg-film text-on-film",
                      )}
                    >
                      {view > 0 ? (
                        label
                      ) : (
                        <>
                          {/* One above the other on a phone, where the views take their room. */}
                          <span className="grid min-w-0 sm:flex sm:items-baseline sm:gap-3">
                            <span className="shrink-0 font-semibold sm:w-14">{ticker}</span>
                            <span className="truncate text-ink-2 max-sm:text-caption">{name}</span>
                          </span>
                          {views.length > 1 && (
                            <span
                              aria-hidden
                              className={cn(
                                CHIP,
                                "ml-auto opacity-0 group-aria-selected:opacity-100 max-[23rem]:hidden pointer-coarse:hidden",
                                chosen && active.view === 0 && "bg-film text-on-film",
                              )}
                            >
                              {label}
                            </span>
                          )}
                        </>
                      )}
                    </Link>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
        <p
          role="status"
          className={cn("px-2.5 py-3 text-sm text-ink-2", (found.length > 0 || !companies) && "sr-only")}
        >
          {companies &&
            (found.length > 0
              ? `${found.length} found`
              : `No company matches “${text.trim()}”. MarketLens has ${companies.length}.`)}
        </p>
      </div>

      <Keys views={views.length > 1} />
    </>
  );
}

/** Which keys do what, for those who have some. */
function Keys({ views }: { views: boolean }) {
  const [slash, chooseSlash] = useState(slashIsOn);
  const keys = [
    ["↑ ↓", "company"],
    ...(views ? [["← →", "view"]] : []),
    ["↵", "open"],
    ["esc", "close"],
  ];
  return (
    <div className="flex items-center gap-4 border-t border-line px-4 py-2.5 text-micro text-ink-3 pointer-coarse:hidden max-sm:hidden">
      {keys.map(([key, what]) => (
        <span key={what} className="whitespace-nowrap">
          <kbd className="font-sans text-ink-2">{key}</kbd> {what}
        </span>
      ))}
      <label className="ml-auto flex items-center gap-1.5 whitespace-nowrap">
        <input
          type="checkbox"
          checked={slash}
          onChange={(event) => {
            chooseSlash(event.target.checked);
            setSlash(event.target.checked);
          }}
        />
        The key / opens this
      </label>
    </div>
  );
}
