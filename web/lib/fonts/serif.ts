import localFont from "next/font/local";

/**
 * Source Serif 4: only what is taken word for word from a filing. A file of its own, because Next
 * preloads a font on the pages that import it. The file is the Latin subset of
 * @fontsource-variable/source-serif-4 5.3.2, under the OFL beside it.
 */
export const serif = localFont({
  src: "./source-serif-4-latin.woff2",
  weight: "200 900",
  display: "optional", // as in sans.ts
  variable: "--font-source-serif",
  adjustFontFallback: "Times New Roman",
});
