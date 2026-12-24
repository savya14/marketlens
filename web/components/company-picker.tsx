"use client"; // It finds while the visitor types.

import { useId, useRef, useState } from "react";

import { CompanyTile } from "@/components/company-logo";
import { SearchIcon } from "@/components/icons";
import { NothingFound, nothingFound } from "@/components/nothing-found";
import { Input } from "@/components/ui/field";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { useEarlyText } from "@/lib/early-text";
import { nextRow, resultsOf } from "@/lib/search";
import { cn } from "@/lib/utils";

export type Listed = Pick<Schemas["CompanyItem"], "ticker" | "name" | "sector">;

export const PILL =
  "inline-flex h-7 items-center rounded-full border border-line bg-card px-3 text-caption font-medium text-ink transition-colors hover:border-film hover:text-film active:bg-film-soft pointer-coarse:h-11 pointer-coarse:px-4";

/**
 * A field that finds one of the given companies. All of them are there as soon as it has the focus, under their
 * sectors. A combobox with a list as ARIA describes it: the focus stays in the field, and the arrow keys go through the
 * list.
 */
export function CompanyPicker({
  companies,
  without = [],
  label,
  placeholder,
  disabled,
  onChoose,
  onNear,
  className,
}: {
  /** All of them, also those that are chosen already: a message can then say so. */
  companies: Listed[];
  /** The tickers that are not offered. */
  without?: string[];
  label: string;
  placeholder: string;
  disabled?: boolean;
  onChoose: (ticker: string) => void;
  /** The pointer or the arrow keys are at a company: what comes next can be prepared. */
  onNear?: (ticker: string) => void;
  className?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);
  const offered = companies.filter(({ ticker }) => !without.includes(ticker));
  const groups = resultsOf(offered, text);
  const rows = groups.flatMap((group) => group.rows);
  const at = (row: number) => rows[row]?.company.ticker;

  function type(next: string) {
    setText(next);
    setOpen(true);
    // Enter takes the first one that fits, but nothing before a letter is typed.
    setActive(next.trim() === "" ? -1 : 0);
  }

  useEarlyText(inputRef, (early) => {
    type(early);
    setOpen(document.activeElement === inputRef.current);
  });

  function choose(ticker: string) {
    setText("");
    setOpen(false);
    setActive(-1);
    onChoose(ticker);
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const chosen = at(active);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const row = open ? nextRow(active, event.key, rows.length) : Math.max(active, 0);
      const ticker = at(row);
      setOpen(true);
      setActive(row);
      if (ticker !== undefined) onNear?.(ticker);
      document.getElementById(`${id}-${row}`)?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter" && open && chosen !== undefined) {
      event.preventDefault();
      choose(chosen);
    } else if (event.key === "Escape" && (open || text !== "")) {
      event.preventDefault();
      if (!open) setText("");
      setOpen(false);
    }
  }

  return (
    <div
      className={cn("relative", className)}
      // The way out of a message without results is in the list, so the focus may go there.
      onBlur={({ currentTarget, relatedTarget }) => {
        if (!currentTarget.contains(relatedTarget)) setOpen(false);
      }}
    >
      <SearchIcon className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
      <Input
        ref={inputRef}
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open && rows[active] ? `${id}-${active}` : undefined}
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        disabled={disabled}
        value={text}
        onChange={(event) => type(event.target.value)}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onKeyDown={onKeyDown}
        className="pl-9"
      />
      {/* It slides and does not grow: a key on the way would measure a smaller list and scroll too short. */}
      <div
        hidden={!open}
        className="absolute inset-x-0 top-full z-30 mt-1.5 overflow-clip rounded-panel border border-line bg-card text-left text-ink shadow-float transition-[opacity,translate] duration-(--arrive) ease-lens starting:-translate-y-2 starting:opacity-0 @xl/main:right-auto @xl/main:w-88 @xl/main:min-w-full"
      >
        <div
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          // A browser stops with Tab at a list that scrolls, and this one closes when the field is left.
          tabIndex={-1}
          // The field keeps the focus, so the next company can be typed at once.
          onPointerDown={(event) => event.pointerType === "mouse" && event.preventDefault()}
          className={cn(
            // On the way up a row stops so low that the title of its sector is seen too.
            "max-h-[min(22rem,50dvh)] scroll-pt-9 scroll-pb-1.5 overflow-y-auto overscroll-contain px-1.5 pb-1.5",
            rows.length === 0 && "hidden",
          )}
        >
          {groups.map(({ name, rows: members }) => {
            const first = rows.findIndex(({ company }) => company === members[0]?.company);
            return (
              <div key={name} role="group" aria-label={name ?? "Found"} className="pt-1.5">
                {name !== null && (
                  <p
                    aria-hidden
                    className="flex h-7 items-center px-2.5 text-micro font-medium tracking-[0.025em] text-ink-2 uppercase"
                  >
                    {name}
                  </p>
                )}
                {members.map(({ company: { ticker, name: sec }, also }, member) => {
                  const row = first + member;
                  return (
                    <div
                      key={ticker}
                      id={`${id}-${row}`}
                      role="option"
                      aria-selected={row === active}
                      onPointerMove={() => {
                        if (row === active) return;
                        setActive(row);
                        onNear?.(ticker);
                      }}
                      onClick={() => choose(ticker)}
                      className="flex h-9 cursor-pointer items-center gap-3 rounded-control px-2.5 text-sm transition-colors active:bg-film-soft aria-selected:bg-film-soft pointer-coarse:h-11"
                    >
                      <CompanyTile ticker={ticker} name={sec} className="size-6" />
                      <span className="min-w-0 truncate font-medium">
                        {companyName(ticker, sec)}
                        {also && <span className="font-normal text-ink-2"> · {also}</span>}
                      </span>
                      <span className="ml-auto shrink-0 text-caption text-ink-3">{ticker}</span>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
        {open && rows.length === 0 && (
          <div className="p-4">
            <NothingFound
              text={text}
              companies={companies}
              without={without}
              offer={({ ticker }, name) => (
                <button type="button" onClick={() => choose(ticker)} className={PILL}>
                  {name}
                </button>
              )}
            />
          </div>
        )}
      </div>
      <Counted open={open} text={text} found={rows.length} companies={companies} />
    </div>
  );
}

/** For a screen reader: how many companies the list has now. */
export function Counted({
  open,
  text,
  found,
  companies,
}: {
  open: boolean;
  text: string;
  found: number;
  companies: Listed[];
}) {
  return (
    <p role="status" className="sr-only">
      {open &&
        (text.trim() === ""
          ? `${found} companies`
          : found > 0
            ? `${found} found`
            : nothingFound(text, companies))}
    </p>
  );
}
