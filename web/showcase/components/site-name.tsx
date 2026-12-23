"use client"; // It rises when it comes into view.

import { useEffect, useRef } from "react";

import { watchEntrances } from "../lib/enter";

/** The name as large as the page is wide. Only a picture: the header says it to everyone. */
export function SiteName() {
  const ref = useRef<HTMLParagraphElement>(null);
  useEffect(() => (ref.current ? watchEntrances([ref.current]) : undefined), []);
  return (
    <p ref={ref} aria-hidden data-enters className="site-name">
      marketlens
    </p>
  );
}
