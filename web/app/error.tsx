"use client"; // Next requires it: the button needs the browser.

import Link from "next/link";

import { Notice } from "@/components/notice";
import { Button, buttonStyle } from "@/components/ui/button";

/** Shown when a page cannot be rendered. The cause is in the server's log, not on the page. */
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <Notice
      title="This page could not be loaded"
      actions={
        <>
          <Button variant="primary" onClick={reset}>
            Try again
          </Button>
          <Link href="/" className={buttonStyle()}>
            See all companies
          </Link>
        </>
      }
    >
      <p>The data service did not answer as expected. Try again in a moment.</p>
      <p>
        If it stays like this, a part of MarketLens may have stopped. In its folder,{" "}
        <code className="font-sans text-sm font-medium text-ink">docker compose up -d --wait</code> starts it
        again.
      </p>
    </Notice>
  );
}
