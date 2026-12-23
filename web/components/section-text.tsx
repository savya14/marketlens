"use client"; // "Load more" asks for the next window from the visitor's own browser.

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { browserGet, explain } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import { formatCount } from "@/lib/format";
import { paragraphsOf } from "@/lib/paragraphs";

const NEXT_WINDOW = 50_000;

type Window = Schemas["SectionWindow"];

/**
 * The text of one section: its first windows came with the page, the rest on request. The app sends
 * one; the showcase, which has no API to ask later, sends them all.
 */
export function SectionText({ initial }: { initial: [Window, ...Window[]] }) {
  const [windows, setWindows] = useState<Window[]>(initial);
  const first = initial[0];
  const [state, setState] = useState<{ loading: boolean; error?: string }>({ loading: false });
  const last = windows.at(-1) ?? first;
  const offset = last.next_offset;

  async function loadMore() {
    if (offset === null) return;
    setState({ loading: true });
    try {
      const next = await browserGet("/v1/filings/{accession}/sections/{item}", {
        path: { accession: first.accession_no, item: first.item_code },
        query: { offset, length: NEXT_WINDOW },
      });
      setWindows([...windows, next]);
      setState({ loading: false });
    } catch (error) {
      setState({ loading: false, error: explain(error) });
    }
  }

  return (
    <>
      <div className="space-y-3 leading-relaxed break-words">
        {paragraphsOf(windows).map((paragraph, index) => (
          <p key={index}>{paragraph}</p>
        ))}
      </div>
      <div className="mt-6 border-t pt-4 text-sm">
        <p role="status" className="text-muted-foreground">
          {offset === null ? "End of the section: " : "Shown so far: "}
          {formatCount(last.offset + last.length)} of {formatCount(first.total_chars)} characters.
        </p>
        {state.error && (
          <p role="alert" className="mt-2">
            {state.error}
          </p>
        )}
        {offset !== null && (
          <Button onClick={loadMore} disabled={state.loading} className="mt-3">
            {state.loading ? "Loading the next part…" : "Load more"}
          </Button>
        )}
      </div>
    </>
  );
}
