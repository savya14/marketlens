"use client"; // It opens the phone's own menu for sharing.

import { useState } from "react";

import { OutIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";

/** Passes the address of this page on. A browser without a menu for that copies it. */
export function ShareButton() {
  const [answer, setAnswer] = useState("");

  async function share() {
    const url = new URL("#install", location.href).href;
    try {
      if ("share" in navigator) {
        await navigator.share({ title: document.title, url });
      } else {
        await (navigator as Navigator).clipboard.writeText(url);
        setAnswer("The link is copied");
      }
    } catch (error) {
      // Closing the menu is an answer too.
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        setAnswer("This browser does not allow it");
      }
    }
  }

  return (
    <p className="mt-3 flex flex-wrap items-center gap-3">
      <Button onClick={share} className="noscript:hidden">
        Share the link
        <OutIcon />
      </Button>
      <span role="status" className="text-ink-2">
        {answer}
      </span>
    </p>
  );
}
