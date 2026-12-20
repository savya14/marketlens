"use client"; // Next requires it: the button needs the browser.

import { Button } from "@/components/ui/button";

/** Shown when a page cannot be rendered. The cause is in the server's log, not on the page. */
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <>
      <h1 className="text-2xl font-semibold">This page could not be loaded</h1>
      <p className="mt-2 mb-6 text-muted-foreground">The data service did not answer as expected.</p>
      <Button onClick={reset}>Try again</Button>
    </>
  );
}
