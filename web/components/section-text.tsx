"use client"; // "Load more" asks for the next window from the visitor's own browser.

import Link from "next/link";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import { Failure } from "@/components/failure";
import { FindBar } from "@/components/find-bar";
import { Skeleton } from "@/components/skeleton";
import { ArrowIcon } from "@/components/icons";
import { Button, buttonStyle } from "@/components/ui/button";
import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import { type Line, linesOf } from "@/lib/lines";
import { paragraphsOf } from "@/lib/paragraphs";
import { followReading } from "@/lib/reading";
import { cn } from "@/lib/utils";

const NEXT_WINDOW = 50_000;
/** The API's largest window, for somebody who wants to search all of it. */
const LARGEST_WINDOW = 100_000;

type Window = Schemas["SectionWindow"];

const LOOK: Record<Line, string | undefined> = {
  text: undefined,
  title: "pt-3 font-semibold text-balance",
  bullet: "relative pl-6",
  aside: "text-caption text-ink-3",
};

/**
 * The text of one section: its first windows came with the page, the rest on request. The app sends
 * one; the showcase, which has no API to ask later, sends them all. The row of tools stays below the bar
 * while the text goes by. `sheet` is the list of sections for a small screen, `children` what stands
 * above the text.
 */
export function SectionText({
  initial,
  sheet,
  next,
  children,
}: {
  initial: [Window, ...Window[]];
  sheet?: ReactNode;
  next?: { href: string; name: string };
  children?: ReactNode;
}) {
  const [windows, setWindows] = useState<Window[]>(initial);
  const first = initial[0];
  const [state, setState] = useState<{ loading: boolean; error?: unknown }>({ loading: false });
  const textRef = useRef<HTMLDivElement>(null);
  const last = windows.at(-1) ?? first;
  const offset = last.next_offset;
  const loaded = last.offset + last.length;
  const total = first.total_chars;
  const paragraphs = useMemo(() => paragraphsOf(windows), [windows]);
  const lines = useMemo(() => linesOf(paragraphs), [paragraphs]);

  useEffect(() => {
    if (textRef.current) return followReading(textRef.current, loaded / total);
  }, [loaded, total]);

  /** The next window, or all that are left. What has arrived stays when a later one fails. */
  async function load(length: number, all = false) {
    setState({ loading: true });
    try {
      for (let from = offset, had = windows; from !== null; ) {
        const window = await browserGet("/v1/filings/{accession}/sections/{item}", {
          path: { accession: first.accession_no, item: first.item_code },
          query: { offset: from, length },
        });
        had = [...had, window];
        setWindows(had);
        from = all ? window.next_offset : null;
      }
      setState({ loading: false });
    } catch (error) {
      setState({ loading: false, error });
    }
  }

  const loadMore = () => load(NEXT_WINDOW);

  return (
    <>
      <div className="sticky top-(--below-bar) z-20 -mx-4 border-b border-line bg-bg px-4 py-2 sm:-mx-6 sm:px-6 @2xl/main:mx-0 @2xl/main:px-8">
        <div className="mx-auto flex flex-wrap items-center gap-2 @2xl/main:max-w-reading">
          {sheet}
          <FindBar
            textRef={textRef}
            paragraphs={paragraphs}
            loaded={loaded}
            total={total}
            loading={state.loading}
            onLoadRest={() => load(LARGEST_WINDOW, true)}
          />
        </div>
        {/* Where the reader is, on a screen without room for the list of sections. */}
        <span
          aria-hidden
          className="absolute inset-x-0 -bottom-px h-0.5 origin-left scale-x-(--read) bg-film @2xl/main:hidden"
        />
      </div>
      <div className="mx-auto max-w-reading pt-7 pb-10 @2xl/main:box-content @2xl/main:px-8">
        {children}
        <div ref={textRef} className="space-y-4 font-serif text-filing break-words">
          {paragraphs.map((paragraph, index) => {
            const line = lines[index] ?? "text";
            return (
              <p key={index} className={LOOK[line]}>
                {line === "bullet" ? <Bullet text={paragraph} /> : paragraph}
              </p>
            );
          })}
        </div>
        {state.loading && (
          // The next lines, at the distance of the lines of the text.
          <div className="mt-6 space-y-[0.85rem]">
            {["w-full", "w-11/12", "w-full", "w-10/12", "w-full", "w-7/12"].map((width, line) => (
              <Skeleton key={line} className={cn("h-4", width)} />
            ))}
          </div>
        )}
        <div className="mt-10 border-t border-line pt-4">
          <p role="status" className="text-caption text-ink-2">
            {offset === null ? "End of the section: " : "Shown so far: "}
            {formatCount(loaded)} of {formatCount(total)} characters.
          </p>
          {state.error !== undefined && (
            <Failure error={state.error} retry={loadMore} className="mt-4" />
          )}
          {offset !== null && state.error === undefined && (
            <Button onClick={loadMore} disabled={state.loading} className="mt-3 noscript:hidden">
              {state.loading ? "Loading the next part…" : "Load more"}
            </Button>
          )}
          {offset === null && next && (
            <Link href={next.href} prefetch={false} className={buttonStyle({}, "mt-4 max-w-full")}>
              <span className="truncate">Next: {next.name}</span>
              <ArrowIcon />
            </Link>
          )}
        </div>
      </div>
    </>
  );
}

/** The sign hangs in the margin of its lines. The words are the filing's, with nothing between. */
function Bullet({ text }: { text: string }) {
  const sign = text.trimStart().charAt(0);
  const at = text.indexOf(sign) + 1;
  return (
    <>
      <span className="absolute left-1">{text.slice(0, at)}</span>
      {text.slice(at)}
    </>
  );
}
