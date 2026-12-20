"use client"; // Next requires it: the button needs the browser.

/** Shown when a page cannot be rendered. The cause is in the server's log, not on the page. */
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <h1 className="text-2xl font-semibold">This page could not be loaded</h1>
      <p className="mt-2 mb-6 text-muted-foreground">The data service did not answer as expected.</p>
      <button type="button" onClick={reset} className="rounded-md border px-3 py-1.5 text-sm">
        Try again
      </button>
    </main>
  );
}
