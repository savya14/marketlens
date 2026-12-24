"use client"; // It waits until the page has loaded.

import { useEffect, useRef } from "react";

/**
 * The film behind the first screen. The page loads the picture of its own theme. When everything else is there, it gets
 * the one of the other theme too: without it, the first change of the theme would show an empty ground (app/hero.css).
 */
export function Film() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const getOther = () => {
      timer = setTimeout(() => ref.current?.setAttribute("data-both", ""), 300);
    };
    if (document.readyState === "complete") getOther();
    else window.addEventListener("load", getOther, { once: true });
    return () => {
      window.removeEventListener("load", getOther);
      clearTimeout(timer);
    };
  }, []);

  return <div ref={ref} aria-hidden className="hero-film" />;
}
