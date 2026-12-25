"use client"; // Pages are cached for five minutes, and "updating now" must not be (spec launch.md 5.1).

import { useEffect, useState } from "react";

import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import { formatDate, formatMoment } from "@/lib/format";
import { cn } from "@/lib/utils";

const WHILE_UPDATING_MS = 10_000;
const OTHERWISE_MS = 60_000;

/** How old the data is, in words. `timeZone` is the visitor's own unless a test sets it. */
export function describeStatus(status: Schemas["DataStatus"], timeZone?: string): string {
  const { newest_filing, last_update, state } = status;
  const sentences = [
    newest_filing === null ? "No filings yet." : `Filings up to ${formatDate(newest_filing)}.`,
  ];
  if (last_update !== null) sentences.push(`Last update: ${formatMoment(last_update, timeZone)}.`);
  if (state === "updating") sentences.push("Updating now…");
  else if (state === "failed")
    sentences.push("The last update did not finish. It is tried again within the hour.");
  else if (last_update === null) sentences.push("Not updated since it was installed.");
  return sentences.join(" ");
}

export function DataStatus() {
  const [status, setStatus] = useState<Schemas["DataStatus"]>();

  useEffect(() => {
    const stop = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function ask() {
      let wait = OTHERWISE_MS;
      try {
        const answer = await browserGet("/v1/status", {}, stop.signal);
        setStatus(answer);
        if (answer.state === "updating") wait = WHILE_UPDATING_MS;
      } catch {
        // The page works without this line: keep what it says and ask again later.
      }
      if (!stop.signal.aborted) timer = setTimeout(ask, wait);
    }
    void ask();
    return () => {
      stop.abort();
      clearTimeout(timer);
    };
  }, []);

  if (!status) return null;
  return (
    <p>
      {status.state !== "idle" && (
        <span
          aria-hidden
          className={cn(
            "mr-2 inline-block size-2 rounded-[1px]",
            status.state === "updating" ? "animate-wait bg-film" : "bg-note",
          )}
        />
      )}
      {describeStatus(status)}
    </p>
  );
}
