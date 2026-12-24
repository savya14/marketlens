import type { Metadata } from "next";
import { Suspense } from "react";

import { CommandPalette } from "@/components/command-palette";
import { ReceiptLayer } from "@/components/receipt-layer";
import { SidebarScript } from "@/components/sidebar";
import { ThemeScript } from "@/components/theme";
import { BackScript, Travel } from "@/components/travel";
import { AddressWatcher } from "@/lib/address";
import { getCompanies } from "@/lib/api/server";
import { sans } from "@/lib/fonts/sans";

import { WithCompanies } from "../components/side-header";
import { HOST } from "../lib/site";

import "./showcase.css";

/** Every page says its own title, sentence and address (lib/site.ts). */
export const metadata: Metadata = {
  metadataBase: new URL(HOST),
  title: { default: "MarketLens: see the filing behind every number", template: "%s | MarketLens" },
  twitter: { card: "summary_large_image" },
};

const VIEWS = [
  { label: "Overview", href: "/companies/TICKER" },
  { label: "Financials", href: "/companies/TICKER/financials" },
];

export default async function ShowcaseLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const companies = (await getCompanies()).map(({ ticker, name, sector }) => ({ ticker, name, sector }));
  return (
    <html lang="en" className={sans.variable} suppressHydrationWarning>
      <head>
        <ThemeScript />
        <SidebarScript />
        <BackScript />
      </head>
      <body className="flex min-h-dvh flex-col text-base">
        <WithCompanies companies={companies}>{children}</WithCompanies>
        <CommandPalette views={VIEWS} companies={companies} all="/companies" />
        <ReceiptLayer />
        <Suspense>
          <AddressWatcher />
          <Travel base="/marketlens" prepares="near" hasWindow />
        </Suspense>
      </body>
    </html>
  );
}
