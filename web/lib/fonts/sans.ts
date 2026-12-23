import localFont from "next/font/local";

/**
 * Instrument Sans: everything we say ourselves. The file is the Latin subset of
 * @fontsource-variable/instrument-sans 5.3.1 (weights 400 to 700), under the OFL beside it.
 */
export const sans = localFont({
  src: "./instrument-sans-latin.woff2",
  weight: "400 700",
  display: "swap",
  variable: "--font-instrument-sans",
  adjustFontFallback: "Arial",
});
