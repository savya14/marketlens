"use client"; // It listens to the keyboard, and asks for the companies when it is first opened.

import Link from "next/link";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";

import { Counted, type Listed, PILL } from "@/components/company-picker";
import { Failure } from "@/components/failure";
import { CloseIcon, SearchIcon } from "@/components/icons";
import { NothingFound } from "@/components/nothing-found";
import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { buttonStyle, iconButton } from "@/components/ui/button";
import { loadCompanies, useCompanies } from "@/lib/companies";
import { companyName } from "@/lib/company-names";
import { closeBack, openFrom } from "@/lib/motion";
import { nextRow, resultsOf } from "@/lib/search";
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
export function SearchButton({
  look,
  className,
  children = "Find a company",
}: {
  look: "row" | "field" | "icon";
  className?: string;
  children?: string;
}) {
  const apple = useSyncExternalStore(never, isApple, () => undefined);
  return (
    <button
      type="button"
      onClick={() => document.dispatchEvent(new Event(OPEN))}
      aria-haspopup="dialog"
      aria-keyshortcuts="Meta+K Control+K"
      title={look === "icon" ? children : undefined}
      className={cn("noscript:hidden", look === "icon" ? iconButton() : BUTTON[look], className)}
    >
      <SearchIcon />
      <span className={cn(look === "row" ? "side-word whitespace-nowrap" : "truncate", look === "icon" && "sr-only")}>{children}</span>
      {look !== "icon" && (
        <kbd
          aria-hidden
          className="side-word ml-auto rounded-[5px] border border-line bg-card px-1.5 font-sans text-micro/5 whitespace-nowrap text-ink-2 pointer-coarse:hidden"
        >
          {apple === false ? "Ctrl K" : "⌘K"}
        </kbd>
      )}
    </button>
  );
}

const BUTTON = {
  row: "side-row flex h-8 w-full items-center gap-2 overflow-clip rounded-row px-2 text-left text-sm transition-colors hover:bg-well active:bg-well-deep pointer-coarse:h-11",
  field:
    "flex h-9 w-full max-w-72 min-w-0 items-center gap-2 rounded-panel border border-control bg-card pr-1.5 pl-3 text-left text-sm text-ink-2 transition-colors hover:border-ink-2 hover:text-ink active:bg-well pointer-coarse:h-11 pointer-coarse:pr-3",
};

/**
 * The search of every page: a dialog with a field over a grid of companies and their views. All companies are in it
 * from the start, under their sectors. The focus stays in the field; the arrow keys move through the grid (the pattern
 * "combobox with a grid popup" of ARIA). On a phone it is a sheet as high as the room above the keyboard. The showcase
 * has no API, so it gives its companies here.
 */
export function CommandPalette({
  views,
  companies,
  all,
}: {
  views: View[];
  companies?: Listed[];
  /** The page with all companies. */
  all: string;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  // The content is made anew each time, so it begins with an empty field.
  const [openings, setOpenings] = useState(0);
  const [open, setOpen] = useState(false);
  const shared = useCompanies();

  function show() {
    const dialog = dialogRef.current;
    if (!dialog || dialog.open) return;
    setOpenings(openings + 1);
    setOpen(true);
    openFrom(dialog);
    if (companies === undefined) void loadCompanies();
  }

  const close = () => dialogRef.current && closeBack(dialogRef.current); // the focus goes back where it was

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

  useEffect(() => {
    const seen = window.visualViewport;
    if (!open || !seen) return;
    // The keyboard of a phone lies over the page. What is left above it is the height of the sheet.
    const fit = () => dialogRef.current?.style.setProperty("--seen", `${Math.round(seen.height)}px`);
    fit();
    seen.addEventListener("resize", fit);
    return () => seen.removeEventListener("resize", fit);
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      aria-label="Find a company"
      onClose={() => setOpen(false)}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => event.target === event.currentTarget && close()}
      className="mx-auto mt-[12vh] mb-auto w-160 max-w-[calc(100vw-1rem)] overflow-clip rounded-window border border-line bg-card p-0 text-ink shadow-float backdrop:bg-scrim backdrop:backdrop-blur-xs max-sm:m-0 max-sm:h-(--seen,100dvh) max-sm:max-h-none max-sm:w-full max-sm:max-w-none max-sm:rounded-none max-sm:border-0"
    >
      {open && (
        <Finder
          key={openings}
          companies={companies ?? shared.companies}
          error={companies ? undefined : shared.error}
          retry={loadCompanies}
          views={views}
          all={all}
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
  all,
  close,
}: {
  companies: Listed[] | undefined;
  error: unknown;
  retry: () => void;
  views: View[];
  all: string;
  close: () => void;
}) {
  const id = useId();
  const [text, setText] = useState("");
  /** The row, and which view in it. A letter makes the first company the chosen one. */
  const [active, setActive] = useState({ row: -1, view: 0 });
  const inputRef = useRef<HTMLInputElement>(null);
  const groups = resultsOf(companies ?? [], text);
  const rows = groups.flatMap((group) => group.rows);
  const cell = (row: number, view: number) => `${id}-${row}-${view}`;

  useEffect(() => inputRef.current?.focus(), []);

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    const { selectionStart, value } = event.currentTarget;
    const atEnd = selectionStart === value.length;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const row = nextRow(active.row, event.key, rows.length);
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

  /** With a key held down a link opens elsewhere, and the search stays. */
  const leave = (event: React.MouseEvent) => {
    if (!event.metaKey && !event.ctrlKey && !event.shiftKey) close();
  };

  return (
    <div className="flex max-h-[min(36rem,76dvh)] flex-col max-sm:h-full max-sm:max-h-none">
      <div className="relative shrink-0 border-b border-line">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-5.5 size-5 -translate-y-1/2 text-ink-3" />
        <input
          ref={inputRef}
          role="combobox"
          aria-label="Ticker or name"
          aria-autocomplete="list"
          aria-haspopup="grid"
          aria-expanded={rows.length > 0}
          aria-controls={`${id}-grid`}
          aria-activedescendant={rows[active.row] ? cell(active.row, active.view) : undefined}
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="go"
          placeholder={companies ? `Search ${companies.length} US companies` : "Ticker or name"}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setActive({ row: event.target.value.trim() === "" ? -1 : 0, view: 0 });
          }}
          onKeyDown={onKeyDown}
          className="h-14 w-full bg-transparent pr-14 pl-14.5 text-base outline-none placeholder:text-ink-3"
        />
        <button
          type="button"
          aria-label="Close"
          title="Close"
          onClick={close}
          className={iconButton("absolute top-1/2 right-2 -translate-y-1/2")}
        >
          <CloseIcon />
        </button>
      </div>

      {/*
        The arrow keys go through it from the field, so it is no stop for the Tab key. The title of a sector goes with its
        companies: one that stays at the top would push the one before it half out. On the way up a row stops so low that
        its title is seen too (scroll-pt).
      */}
      <div tabIndex={-1} className="min-h-0 flex-1 scroll-pt-10 scroll-pb-2 overflow-y-auto overscroll-contain px-2 pb-2 outline-none">
        {error !== undefined && <Failure error={error} retry={retry} className="m-3" />}
        {companies === undefined && error === undefined && (
          <>
            <span className="sr-only">Loading the companies…</span>
            {Array.from({ length: 8 }, (_, row) => (
              <Skeleton key={row} className="m-2.5 h-7" />
            ))}
          </>
        )}
        <div role="grid" id={`${id}-grid`} aria-label="Companies">
          {groups.map(({ name: group, rows: members }) => {
            const first = rows.findIndex(({ company }) => company === members[0]?.company);
            return (
              <div key={group} role="rowgroup" aria-label={group ?? "Found"} className="pt-2">
                {group !== null && (
                  <p
                    aria-hidden
                    className="flex h-8 items-center justify-between px-3 text-micro font-medium tracking-[0.025em] text-ink-2 uppercase"
                  >
                    {group}
                    <span className="tabular-nums">{members.length}</span>
                  </p>
                )}
                {members.map(({ company: { ticker, name: sec, sector }, also }, member) => {
                  const row = first + member;
                  const chosen = row === active.row;
                  const name = companyName(ticker, sec);
                  return (
                    <div
                      key={ticker}
                      role="row"
                      aria-selected={chosen}
                      // The field keeps the focus, so typing goes on after a look with the mouse.
                      onPointerDown={(event) => event.pointerType === "mouse" && event.preventDefault()}
                      onPointerMove={() => !chosen && setActive({ row, view: 0 })}
                      className="group relative flex h-12 items-center gap-1 rounded-panel pr-2.5 text-sm transition-colors active:bg-well-deep aria-selected:bg-well"
                    >
                      {views.map(({ label, href }, view) => (
                        <div
                          key={label}
                          role="gridcell"
                          id={cell(row, view)}
                          className={cn(view === 0 && "flex h-full min-w-0 flex-1 items-center", view > 0 && "max-sm:hidden")}
                        >
                          <Link
                            href={href.replace("TICKER", ticker)}
                            prefetch={false}
                            tabIndex={-1}
                            aria-label={`${ticker}, ${name}: ${label}`}
                            onClick={leave}
                            className={cn(
                              view === 0
                                ? "flex h-full min-w-0 flex-1 items-center gap-3 pl-2"
                                : cn(CHIP, "opacity-0 group-aria-selected:opacity-100"),
                              view > 0 && chosen && view === active.view && "bg-film text-on-film",
                            )}
                          >
                            {view > 0 ? (
                              label
                            ) : (
                              <>
                                <span className="grid size-8 shrink-0 place-items-center rounded-row border border-line bg-band text-ink-2 transition-colors group-aria-selected:border-film/40 group-aria-selected:bg-film-soft group-aria-selected:text-film">
                                  <SectorIcon sector={sector} />
                                </span>
                                <span className="min-w-0 truncate leading-5">
                                  <span className="font-medium" data-name={ticker}>
                                    {name}
                                    {also && <span className="font-normal text-ink-2"> · {also}</span>}
                                  </span>
                                  <span className="block truncate text-micro/4 text-ink-2">
                                    {ticker}
                                    {/* Under its title a sector need not be said again. */}
                                    {group === null && sector && ` · ${sector}`}
                                  </span>
                                </span>
                                {views.length > 1 && (
                                  <span
                                    aria-hidden
                                    className={cn(
                                      CHIP,
                                      "ml-auto opacity-0 group-aria-selected:opacity-100 max-sm:hidden",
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
            );
          })}
        </div>
        {companies && rows.length === 0 && (
          <div className="p-3">
            <NothingFound
              text={text}
              companies={companies}
              all={
                <Link href={all} prefetch={false} onClick={leave} className={buttonStyle()}>
                  See all {companies.length}
                </Link>
              }
              offer={({ ticker }, name) => (
                <Link
                  href={(views[0]?.href ?? "/").replace("TICKER", ticker)}
                  prefetch={false}
                  onClick={leave}
                  className={PILL}
                >
                  {name}
                </Link>
              )}
            />
          </div>
        )}
        <Counted open={companies !== undefined} text={text} found={rows.length} companies={companies ?? []} />
      </div>

      <Keys views={views.length > 1} />
    </div>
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
    <div className="flex shrink-0 items-center gap-4 border-t border-line px-4 py-2.5 text-micro text-ink-3 pointer-coarse:hidden max-sm:hidden">
      {keys.map(([key, what]) => (
        <span key={what} className="whitespace-nowrap">
          <kbd className="mr-1 inline-block rounded-[5px] border border-line bg-band px-1.5 font-sans text-micro/5 text-ink-2">
            {key}
          </kbd>
          {what}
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
