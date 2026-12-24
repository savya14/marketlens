"use client"; // It listens to the scroll and writes CSS variables; nothing renders again.

import { useEffect } from "react";

import { watchEntrances } from "../lib/enter";
import { followScroll } from "../lib/follow";

/** Once on every page with drawings: everything in <main> that follows the scroll or arrives with it does so from here. */
export function ScrollFollower() {
  useEffect(() => {
    const page = document.getElementById("content");
    if (!page || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const stops = [followScroll(page), watchEntrances(page.querySelectorAll("[data-enters]"))];
    return () => stops.forEach((stop) => stop());
  }, []);
  return null;
}
