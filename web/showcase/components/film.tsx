"use client"; // It waits until the page has loaded.

import { useEffect, useRef } from "react";

import tallDark from "../film/first-tall-dark.avif";
import tallLight from "../film/first-tall-light.avif";
import wideDark from "../film/first-wide-dark.avif";
import wideLight from "../film/first-wide-light.avif";

/** The same conditions as in app/hero.css. Who has chosen another theme than the system's gets the tiny copy first. */
const WIDE = "((width >= 48rem) or (orientation: landscape))";
const FIRST = [
  { picture: wideLight, media: `${WIDE} and (not (prefers-color-scheme: dark))` },
  { picture: wideDark, media: `${WIDE} and (prefers-color-scheme: dark)` },
  { picture: tallLight, media: `(not ${WIDE}) and (not (prefers-color-scheme: dark))` },
  { picture: tallDark, media: `(not ${WIDE}) and (prefers-color-scheme: dark)` },
];

/**
 * The film behind the first screen. A small version of the picture comes with the page itself. When everything else is
 * there, it gets the real one of its own theme, and then the one of the other theme: without it, the first change of
 * the theme would show a rough ground (app/hero.css).
 */
export function Film() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const getOthers = () => {
      ref.current?.setAttribute("data-sharp", "");
      timer = setTimeout(() => ref.current?.setAttribute("data-both", ""), 300);
    };
    if (document.readyState === "complete") getOthers();
    else window.addEventListener("load", getOthers, { once: true });
    return () => {
      window.removeEventListener("load", getOthers);
      clearTimeout(timer);
    };
  }, []);

  return (
    <>
      {FIRST.map(({ picture, media }) => (
        <link key={media} rel="preload" as="image" type="image/avif" href={picture.src} media={media} fetchPriority="high" />
      ))}
      <div ref={ref} aria-hidden className="hero-film" />
    </>
  );
}
