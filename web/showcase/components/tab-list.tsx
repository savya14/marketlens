"use client"; // The arrow keys go from tab to tab.

import { type KeyboardEvent, type ReactNode, useLayoutEffect, useRef } from "react";

import { slideMark } from "@/lib/motion";

const STEPS: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/** The tab that a key leads to, or nothing for another key. */
export function tabAfter(key: string, at: number, count: number): number | undefined {
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  const step = STEPS[key];
  return step === undefined ? undefined : (at + step + count) % count;
}

/**
 * A row or a column of tabs as ARIA describes them: Tab reaches the chosen one, the arrow keys the others. The
 * panels have the ids `{id}-{name}-panel`.
 */
export function TabList<T extends string>({
  id,
  label,
  tabs,
  chosen,
  onChoose,
  upright = false,
  className,
  tabClassName,
}: {
  id: string;
  label: string;
  tabs: { name: T; content: ReactNode }[];
  chosen: T;
  onChoose: (name: T) => void;
  upright?: boolean;
  className?: string;
  tabClassName?: string;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const before = useRef(chosen);

  useLayoutEffect(() => {
    const tabOf = (name: T) => document.getElementById(`${id}-${name}`);
    slideMark(tabOf(before.current), tabOf(chosen));
    before.current = chosen;
  }, [id, chosen]);

  function onKeyDown(event: KeyboardEvent) {
    const next = tabAfter(event.key, tabs.findIndex(({ name }) => name === chosen), tabs.length);
    const tab = next === undefined ? undefined : tabs[next];
    if (next === undefined || tab === undefined) return;
    event.preventDefault();
    onChoose(tab.name);
    listRef.current?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus();
  }

  return (
    <div
      ref={listRef}
      role="tablist"
      aria-label={label}
      aria-orientation={upright ? "vertical" : undefined}
      onKeyDown={onKeyDown}
      className={className}
    >
      {tabs.map(({ name, content }) => (
        <button
          key={name}
          type="button"
          role="tab"
          id={`${id}-${name}`}
          aria-selected={name === chosen}
          aria-controls={`${id}-${name}-panel`}
          tabIndex={name === chosen ? undefined : -1}
          onClick={() => onChoose(name)}
          className={tabClassName}
        >
          {content}
        </button>
      ))}
    </div>
  );
}

/** What goes on the panel of a tab. */
export function panelOf(id: string, name: string) {
  return { id: `${id}-${name}-panel`, role: "tabpanel", "aria-labelledby": `${id}-${name}` } as const;
}
