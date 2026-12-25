"use client"; // Only the browser knows what is on the screen.

import { type ReactNode, useEffect, useRef } from "react";

/**
 * Comes back onto the screen when `about` changes: a choice made further down the page changes what is
 * here, and nobody should have to look for it. It does not move the page if it can be seen.
 */
export function KeepInView({ about, children }: { about: string; children: ReactNode }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const lastRef = useRef(about);

  useEffect(() => {
    if (lastRef.current === about) return;
    lastRef.current = about;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    boxRef.current?.scrollIntoView({ block: "nearest", behavior: still ? "instant" : "smooth" });
  }, [about]);

  return <div ref={boxRef}>{children}</div>;
}
