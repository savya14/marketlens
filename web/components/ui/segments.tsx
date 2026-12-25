"use client"; // Its mark slides from the old choice to the new one.

import Link from "next/link";
import { type ReactNode, useLayoutEffect, useRef } from "react";

import { slideMark } from "@/lib/motion";
import { cn } from "@/lib/utils";

const FRAME =
  "isolate inline-flex h-9 items-center rounded-panel border border-control bg-card px-0.75 text-sm font-medium pointer-coarse:h-11";
/**
 * What is hit is as high as the frame: 44 px on a touch screen.
 * The chosen one is `aria-current` in a row of links and `aria-pressed` in a row of buttons.
 */
const SEGMENT =
  "relative inline-flex h-[calc(100%-6px)] items-center rounded-[7px] px-3 whitespace-nowrap text-ink-2 transition-colors hover:text-ink active:text-film aria-pressed:text-film aria-[current=page]:text-film after:absolute after:inset-x-0 after:-inset-y-1";

/** Where the mark was when a link was clicked: the page of the link has a row of its own, with the mark elsewhere. */
let left: { box: DOMRect; at: number } | undefined;
const FRESH = 1500;

/** It lies behind the words of the chosen one. */
const MARK = "absolute inset-0 -z-1 rounded-[7px] bg-film-soft";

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
  const mark = useRef<HTMLSpanElement>(null);
  const at = options.findIndex(({ current }) => current);

  useLayoutEffect(() => {
    if (left && performance.now() - left.at < FRESH) slideMark(left.box, mark.current, null);
    left = undefined;
  }, [at]);

  return (
    <nav
      aria-label={label}
      onClick={() => {
        if (mark.current) left = { box: mark.current.getBoundingClientRect(), at: performance.now() };
      }}
      className={cn(FRAME, className)}
    >
      {options.map(({ href, text, current }) => (
        <Link
          key={href}
          href={href}
          prefetch={false}
          scroll={false}
          aria-current={current ? "page" : undefined}
          className={SEGMENT}
        >
          {current && <span aria-hidden ref={mark} className={MARK} />}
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
  const frame = useRef<HTMLDivElement>(null);
  const names = Object.keys(options) as T[];
  const at = names.indexOf(chosen);
  const before = useRef(at);

  useLayoutEffect(() => {
    const buttons = frame.current?.children;
    slideMark(buttons?.[before.current], buttons?.[at], "::before");
    before.current = at;
  }, [at]);

  return (
    <div ref={frame} role="group" aria-label={label} className={cn(FRAME, className)}>
      {names.map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === chosen}
          onClick={() => onChoose(option)}
          className={cn(
            SEGMENT,
            "aria-pressed:before:absolute aria-pressed:before:inset-0 aria-pressed:before:-z-1 aria-pressed:before:rounded-[7px] aria-pressed:before:bg-film-soft",
          )}
        >
          {options[option]}
        </button>
      ))}
    </div>
  );
}
