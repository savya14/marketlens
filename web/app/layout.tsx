import type { Metadata } from "next";
import { Suspense } from "react";

import { CommandPalette, type View } from "@/components/command-palette";
import { CompareIcon, DashboardIcon, FilingsIcon } from "@/components/icons";
import { LIST_ID, type Places } from "@/components/nav-links";
import { ReceiptLayer } from "@/components/receipt-layer";
import { SidebarScript } from "@/components/sidebar";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { ThemeScript } from "@/components/theme";
import { BackScript, Travel } from "@/components/travel";
import { AddressWatcher } from "@/lib/address";
import { sans } from "@/lib/fonts/sans";
import { cn } from "@/lib/utils";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MarketLens", template: "%s | MarketLens" },
  description: "SEC filings and financials of 50 US companies",
};

const PLACES: Places = {
  groups: [
    {
      name: "Research",
      places: [
    { href: "/", label: "Dashboard", icon: <DashboardIcon />, within: ["/companies"], counts: true },
    { href: "/filings", label: "Filings", icon: <FilingsIcon /> },
    { href: "/compare", label: "Compare", icon: <CompareIcon /> },
      ],
    },
  ],
  list: "/",
};

/** What the search offers for a company. */
const VIEWS: View[] = [
  { label: "Overview", href: "/companies/TICKER" },
  { label: "Financials", href: "/companies/TICKER/financials" },
  { label: "Compare", href: "/compare?tickers=TICKER" },
];

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // The scripts set `data-theme` and `data-sidebar` before React sees the page.
    <html lang="en" className={cn(sans.variable, "has-sidebar")} suppressHydrationWarning>
      <head>
        <ThemeScript />
        <SidebarScript />
        <BackScript />
      </head>
      <body className="text-base lg:flex">
        <SiteHeader places={PLACES} />
        <div className="flex min-h-dvh min-w-0 flex-1 flex-col max-lg:min-h-[calc(100dvh-var(--bar))]">
          <main id="content" tabIndex={-1} className="flex-1 px-4 pt-6 outline-none sm:px-6 lg:px-8 lg:pt-7">
            {/* Its parts fit themselves to this width: the sidebar takes a part of the window, or does not. */}
            <div className="@container/main mx-auto max-w-app">{children}</div>
          </main>
          <SiteFooter />
        </div>
        <CommandPalette views={VIEWS} all={`/#${LIST_ID}`} />
        <ReceiptLayer />
        <Suspense>
          <AddressWatcher />
          <Travel prepares="pressed" />
        </Suspense>
      </body>
    </html>
  );
}
