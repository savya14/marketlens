"use client"; // "Load more" asks for the next page from the visitor's own browser.

import { useState } from "react";

import { Failure } from "@/components/failure";
import { FilingsTable } from "@/components/filings-table";
import { Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import type { Form } from "@/lib/filings";
import { formatCount, formatDate } from "@/lib/format";

/** The filings that came with the page, and those that the reader asks for after them. */
export function MoreFilings({
  form,
  first,
  pageSize,
}: {
  form: Form | undefined;
  first: Schemas["FilingsPage"];
  pageSize: number;
}) {
  const [pages, setPages] = useState([first]);
  const [state, setState] = useState<{ loading: boolean; error?: unknown }>({ loading: false });
  const filings = pages.flatMap((page) => page.filings);
  const cursor = pages.at(-1)?.next_cursor ?? null;
  const oldest = filings.at(-1);

  async function loadMore() {
    setState({ loading: true });
    try {
      const next = await browserGet("/v1/filings", { query: { form, cursor, limit: pageSize } });
      setPages([...pages, next]);
      setState({ loading: false });
    } catch (error) {
      setState({ loading: false, error });
    }
  }

  return (
    <>
      <FilingsTable filings={filings} />
      {state.loading &&
        Array.from({ length: 8 }, (_, row) => <Skeleton key={row} className="mt-px h-9" />)}
      {oldest && (
        <p role="status" className="mt-4 text-caption text-ink-2">
          {formatCount(filings.length)} filings, back to {formatDate(oldest.filing_date)}.
          {cursor === null && " There are no older ones here."}
        </p>
      )}
      {state.error !== undefined && (
        <Failure error={state.error} retry={loadMore} className="mt-4" />
      )}
      {cursor !== null && state.error === undefined && (
        <Button onClick={loadMore} disabled={state.loading} className="mt-4 noscript:hidden">
          {state.loading ? "Loading older filings…" : "Load older filings"}
        </Button>
      )}
    </>
  );
}
