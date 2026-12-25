"use client"; // It listens to the scroll and writes CSS variables; nothing renders again.

import { useEffect } from "react";

import { watchEntrances } from "../lib/enter";
import { followScroll } from "../lib/follow";
import { namePieces } from "../lib/point";

/** Once on every page with drawings: everything in <main> that follows the scroll or arrives with it does so from here. */
export function ScrollFollower() {
  useEffect(() => {
    const page = document.getElementById("content");
    if (!page) return;
    const stops = [namePieces(page)];
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches)
      stops.push(followScroll(page), watchEntrances(page.querySelectorAll("[data-enters]")));
    return () => stops.forEach((stop) => stop());
  }, []);
  return null;
}
