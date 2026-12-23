"use client"; // It finds while the visitor types.

import { useId, useRef, useState } from "react";

import { SearchIcon } from "@/components/icons";
import { Input } from "@/components/ui/field";
import type { Schemas } from "@/lib/api/client";
import { useEarlyText } from "@/lib/early-text";
import { bestFirst, nextRow } from "@/lib/search";
import { cn } from "@/lib/utils";

export type Listed = Pick<Schemas["CompanyItem"], "ticker" | "name">;

/**
 * A field that finds one of the given companies: the search of the palette, for choosing. A combobox
 * with a list as ARIA describes it: the focus stays in the field, and the arrow keys go through the list.
 */
export function CompanyPicker({
  companies,
  label,
  placeholder,
  disabled,
  none,
  onChoose,
  className,
  inputClassName,
}: {
  companies: Listed[];
  label: string;
  placeholder: string;
  disabled?: boolean;
  /** What to do when nothing is found, if that is not to type something else. */
  none?: string;
  onChoose: (ticker: string) => void;
  className?: string;
  inputClassName?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const found = bestFirst(companies, text);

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
    const chosen = found[active];
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const row = open ? nextRow(active, event.key, found.length) : Math.max(active, 0);
      setOpen(true);
      setActive(row);
      listRef.current?.children[row]?.scrollIntoView({ block: "nearest" });
    } else if (event.key === "Enter" && open && chosen) {
      event.preventDefault();
      choose(chosen.ticker);
    } else if (event.key === "Escape" && (open || text !== "")) {
      event.preventDefault();
      if (!open) setText("");
      setOpen(false);
    }
  }

  return (
    <div className={cn("relative", className)}>
      <SearchIcon className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
      <Input
        ref={inputRef}
        role="combobox"
        aria-label={label}
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open && found[active] ? `${id}-${active}` : undefined}
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        disabled={disabled}
        value={text}
        onChange={(event) => type(event.target.value)}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        className={cn("pl-9", inputClassName)}
      />
      <div
        hidden={!open}
        // The field keeps the focus, so the next company can be typed at once.
        onPointerDown={(event) => event.preventDefault()}
        className="absolute inset-x-0 top-full z-30 mt-1.5 rounded-panel border border-line bg-bg p-1.5 text-ink shadow-float @xl/main:right-auto @xl/main:w-80 @xl/main:min-w-full"
      >
        <ul
          ref={listRef}
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          // A browser stops with Tab at a list that scrolls, and this one closes when the field is left.
          tabIndex={-1}
          className="max-h-72 overflow-y-auto overscroll-contain"
        >
          {found.map(({ ticker, name }, at) => (
            <li
              key={ticker}
              id={`${id}-${at}`}
              role="option"
              aria-selected={at === active}
              onPointerMove={() => at !== active && setActive(at)}
              onClick={() => choose(ticker)}
              className="flex h-9 cursor-pointer items-center gap-3 rounded-control px-2.5 text-sm aria-selected:bg-film-soft pointer-coarse:h-11"
            >
              <span className="w-14 shrink-0 font-semibold">{ticker}</span>
              <span className="truncate text-ink-2">{name}</span>
            </li>
          ))}
        </ul>
        <p role="status" className={cn("px-2.5 py-2 text-sm text-ink-2", found.length > 0 && "sr-only")}>
          {open && (found.length > 0 ? `${found.length} found` : `No company matches “${text.trim()}”. ${none ?? ""}`)}
        </p>
      </div>
    </div>
  );
}
