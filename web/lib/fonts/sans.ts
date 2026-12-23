import localFont from "next/font/local";

/*
 * `optional`: the font is preloaded, and the first paint waits a moment for it. If it is still not there, the page
 * keeps the fallback, which has the same measures, and never changes its type while someone reads.
 */

/**
 * Figtree: everything we say ourselves, except headlines, and every number. The file is the Latin subset of
 * @fontsource-variable/figtree 5.3.1 (weights 300 to 900), under the OFL beside it.
 */
const figtree = localFont({
  src: "./figtree-latin.woff2",
  weight: "300 900",
  display: "optional",
  variable: "--font-figtree",
  adjustFontFallback: "Arial",
});

/**
 * Cal Sans: headlines and the titles of pages. It has one weight, which looks like a semibold. The file is
 * the Latin subset of @fontsource/cal-sans 5.3.1, under the OFL beside it.
 */
const calSans = localFont({
  src: "./cal-sans-latin.woff2",
  weight: "400",
  display: "optional",
  variable: "--font-cal-sans",
  adjustFontFallback: "Arial",
});

/** Both, for the root of a page. */
export const sans = { variable: `${figtree.variable} ${calSans.variable}` };
