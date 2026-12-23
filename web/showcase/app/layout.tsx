import type { Metadata } from "next";

import { ReceiptLayer } from "@/components/receipt-layer";
import { ThemeScript } from "@/components/theme";
import { apiGet } from "@/lib/api/server";
import { sans } from "@/lib/fonts/sans";
import { serif } from "@/lib/fonts/serif";
import { cn } from "@/lib/utils";

import { ShowcaseFooter } from "../components/showcase-footer";
import { dataLine, SITE } from "../lib/demo";

import "./showcase.css";

/** What a link to the site looks like elsewhere. The picture is opengraph-image.jpg (scripts/film.mjs). */
export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: {
    default: "MarketLens: see the filing behind every number",
    template: "%s | MarketLens",
  },
  description:
    "Financials and reports of US companies, straight from their SEC filings. Free and open source.",
  openGraph: { siteName: "MarketLens", type: "website", locale: "en_US" },
  twitter: { card: "summary_large_image" },
};

export default async function ShowcaseLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const { newest_filing } = await apiGet("/v1/status", {});
  return (
    <html lang="en" className={cn(sans.variable, serif.variable)} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="flex min-h-dvh flex-col text-base">
        {children}
        <ShowcaseFooter data={dataLine(newest_filing, process.env.SHOWCASE_REFRESHED)} />
        <ReceiptLayer />
      </body>
    </html>
  );
}
