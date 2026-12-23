"use client"; // It listens to the scroll and writes CSS variables; nothing renders again.

import { useEffect } from "react";

import { followScroll } from "../lib/follow";

/** Once on the start page: everything in <main> that follows the scroll does so from here. */
export function ScrollFollower() {
  useEffect(() => {
    const page = document.getElementById("content");
    if (page && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return followScroll(page);
    }
  }, []);
  return null;
}
