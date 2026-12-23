import type { Metadata } from "next";

import { CommandPalette, type View } from "@/components/command-palette";
import { CompaniesIcon, CompareIcon, FilingsIcon } from "@/components/icons";
import type { Place } from "@/components/nav-links";
import { ReceiptLayer } from "@/components/receipt-layer";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { ThemeScript } from "@/components/theme";
import { sans } from "@/lib/fonts/sans";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MarketLens", template: "%s | MarketLens" },
  description: "SEC filings and financials of 50 US companies",
};

const PLACES: Place[] = [
  { href: "/", label: "Companies", icon: <CompaniesIcon />, within: ["/companies"] },
  { href: "/filings", label: "Filings", icon: <FilingsIcon />, within: [] },
  { href: "/compare", label: "Compare", icon: <CompareIcon />, within: [] },
];

/** What the search offers for a company. */
const VIEWS: View[] = [
  { label: "Overview", href: "/companies/TICKER" },
  { label: "Financials", href: "/companies/TICKER/financials" },
  { label: "Compare", href: "/compare?tickers=TICKER" },
];

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // The script sets `data-theme` before React sees the page.
    <html lang="en" className={sans.variable} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="flex min-h-dvh flex-col text-base">
        <SiteHeader places={PLACES}>
          <CommandPalette views={VIEWS} />
        </SiteHeader>
        <main
          id="content"
          tabIndex={-1}
          className="mx-auto w-full max-w-app flex-1 px-4 py-8 outline-none sm:px-6 lg:px-8"
        >
          {children}
        </main>
        <SiteFooter />
        <ReceiptLayer />
      </body>
    </html>
  );
}
