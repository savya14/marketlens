"use client"; // It counts the seconds down.

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/** The seconds a visitor over the limit has to wait, or null for any other failure. */
export function waitOf(error: unknown): number | null {
  return error instanceof ApiError && error.status === 429 ? (error.retryAfter ?? 60) : null;
}

/**
 * What the browser could not get, and what to do about it. The button works at all times: the clock is
 * the server's, and trying too early costs nothing.
 */
export function Failure({
  error,
  retry,
  className,
}: {
  error: unknown;
  retry: () => void;
  className?: string;
}) {
  const wait = waitOf(error);
  return (
    <div className={cn("border-l-2 border-negative py-1 pl-4 text-sm", className)}>
      <p className="mb-3">
        <span role="alert">
          {wait === null
            ? "The data service did not answer as expected."
            : "Too many requests from your address."}
        </span>{" "}
        {wait !== null && <Countdown key={wait} from={wait} />}
      </p>
      <Button onClick={retry}>Try again</Button>
    </div>
  );
}

function Countdown({ from }: { from: number }) {
  const [left, setLeft] = useState(from);

  useEffect(() => {
    const until = Date.now() + from * 1_000;
    const timer = setInterval(() => {
      const seconds = Math.max(0, Math.ceil((until - Date.now()) / 1_000));
      setLeft(seconds);
      if (seconds === 0) clearInterval(timer);
    }, 1_000);
    return () => clearInterval(timer);
  }, [from]);

  return (
    <span role="timer" className="tabular-nums">
      {left > 0 ? `Try again in ${left} s.` : "You can try again now."}
    </span>
  );
}
