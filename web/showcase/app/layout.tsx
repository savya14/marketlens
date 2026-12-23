import type { Metadata } from "next";

import { SiteHeader } from "@/components/site-header";
import { apiGet } from "@/lib/api/server";

import { dataLine } from "../lib/demo";

import "./showcase.css";

export const metadata: Metadata = {
  title: { default: "MarketLens", template: "%s | MarketLens" },
  description: "SEC filings and financials of US companies, each number with its source",
};

export default async function ShowcaseLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const { newest_filing } = await apiGet("/v1/status", {});
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <SiteHeader />
        <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8">{children}</main>
        <footer className="border-t">
          <div className="mx-auto max-w-5xl space-y-1 px-4 py-6 text-sm text-muted-foreground">
            {/* scripts/showcase.py looks for the first sentence on every page. */}
            <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
            <p>{dataLine(newest_filing, process.env.SHOWCASE_REFRESHED)}</p>
          </div>
        </footer>
      </body>
    </html>
  );
}
