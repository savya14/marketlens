import type { Metadata } from "next";

import { CompaniesIcon, CompareIcon } from "@/components/icons";
import type { Place } from "@/components/nav-links";
import { ReceiptLayer } from "@/components/receipt-layer";
import { SiteHeader } from "@/components/site-header";
import { ThemeScript } from "@/components/theme";
import { apiGet } from "@/lib/api/server";
import { sans } from "@/lib/fonts/sans";

import { dataLine } from "../lib/demo";

import "./showcase.css";

export const metadata: Metadata = {
  title: { default: "MarketLens", template: "%s | MarketLens" },
  description: "SEC filings and financials of US companies, each number with its source",
};

const PLACES: Place[] = [
  { href: "/", label: "Companies", icon: <CompaniesIcon />, within: ["/companies"] },
  { href: "/compare", label: "Compare", icon: <CompareIcon />, within: [] },
];

export default async function ShowcaseLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const { newest_filing } = await apiGet("/v1/status", {});
  return (
    <html lang="en" className={sans.variable} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="flex min-h-dvh flex-col text-base">
        <SiteHeader places={PLACES} />
        <main
          id="content"
          tabIndex={-1}
          className="mx-auto w-full max-w-app flex-1 px-4 py-8 outline-none sm:px-6 lg:px-8"
        >
          {children}
        </main>
        <footer className="mt-16 border-t border-line pb-14 md:pb-0">
          <div className="mx-auto max-w-app space-y-1 px-4 py-6 text-caption text-ink-2 sm:px-6 lg:px-8">
            {/* scripts/showcase.py looks for the first sentence on every page. */}
            <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
            <p>{dataLine(newest_filing, process.env.SHOWCASE_REFRESHED)}</p>
          </div>
        </footer>
        <ReceiptLayer />
      </body>
    </html>
  );
}
