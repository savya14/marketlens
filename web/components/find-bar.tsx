"use client"; // It searches the text that the page has, while the reader types.

import { type RefObject, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";

import { ChevronIcon, SearchIcon } from "@/components/icons";
import { Button, iconButton } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { useEarlyText } from "@/lib/early-text";
import { findAll, matchFrom, MOST_MATCHES, SHORTEST_QUERY } from "@/lib/find";
import { clearMarks, markMatches, paragraphInView, showMatch } from "@/lib/find-marks";
import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Finds words in the loaded text of a section. `textRef` is the element whose children are the
 * paragraphs. When a part is missing, it says which part it has searched, and offers to load the rest.
 */
export function FindBar({
  textRef,
  paragraphs,
  loaded,
  total,
  loading,
  onLoadRest,
}: {
  textRef: RefObject<HTMLDivElement | null>;
  paragraphs: string[];
  loaded: number;
  total: number;
  loading: boolean;
  onLoadRest: () => void;
}) {
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const asked = useDeferredValue(query);
  const matches = useMemo(() => findAll(paragraphs, asked), [paragraphs, asked]);
  const searching = asked.trim().length >= SHORTEST_QUERY;
  const inputRef = useRef<HTMLInputElement>(null);

  useEarlyText(inputRef, setQuery);

  useEffect(() => {
    if (textRef.current) markMatches(textRef.current, matches, at);
    return clearMarks;
  }, [textRef, matches, at]);

  function ask(words: string) {
    setQuery(words);
    const text = textRef.current;
    if (!text) return;
    // It begins where the reader is, like the browser's own search.
    const found = findAll(paragraphs, words);
    const first = matchFrom(found, paragraphInView(text));
    setAt(first);
    showMatch(text, found[first]);
  }

  function step(by: 1 | -1) {
    if (matches.length === 0) return;
    const next = (at + by + matches.length) % matches.length;
    setAt(next);
    if (textRef.current) showMatch(textRef.current, matches[next]);
  }

  return (
    // Its parts lie in the row of tools itself, so on a phone what comes with a search gets whole lines.
    <search className="contents noscript:hidden">
      <div className="relative min-w-40 flex-1">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
        <Input
          ref={inputRef}
          type="search"
          aria-label="Find in this section"
          placeholder="Find in this section"
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="search"
          value={query}
          onChange={(event) => ask(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              step(event.shiftKey ? -1 : 1);
            } else if (event.key === "Escape" && query !== "") {
              event.preventDefault();
              ask("");
            }
          }}
          className="pl-9"
        />
      </div>
      {searching && (
        <div className="flex items-center gap-1 @max-xl/main:w-full">
          <Step label="Previous match" onClick={() => step(-1)} up />
          <Step label="Next match" onClick={() => step(1)} />
          <p role="status" className="ml-1 min-w-22 text-caption text-ink-2 tabular-nums">
            {matches.length === 0
              ? "Not found"
              : `${formatCount(at + 1)} of ${formatCount(matches.length)}${matches.length === MOST_MATCHES ? "+" : ""}`}
          </p>
          {loaded < total && (
            <Button onClick={onLoadRest} disabled={loading} className="ml-auto">
              {loading ? "Loading the rest…" : "Load the rest"}
            </Button>
          )}
        </div>
      )}
      {searching && loaded < total && (
        <p className="w-full text-caption text-ink-2">
          Searched: the first {formatCount(loaded)} of {formatCount(total)} characters.
        </p>
      )}
    </search>
  );
}

function Step({ label, onClick, up }: { label: string; onClick: () => void; up?: boolean }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} className={iconButton()}>
      <ChevronIcon className={cn(up && "rotate-180")} />
    </button>
  );
}
