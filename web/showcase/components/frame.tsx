import type { ReactNode } from "react";

import { Page } from "@/components/page";
import { apiGet } from "@/lib/api/server";

import { dataLine } from "../lib/demo";
import { SideHeader } from "./side-header";

/** Every page but the start page: the sidebar with the brand, the search and the places, and the page beside it. */
export async function Frame({ children }: { children: ReactNode }) {
  const { newest_filing } = await apiGet("/v1/status", {});
  return (
    <Page className="has-sidebar flex-1 lg:flex">
      <SideHeader />
      <div className="flex min-w-0 flex-1 flex-col lg:min-h-dvh">
        <main id="content" tabIndex={-1} className="flex-1 px-4 pt-6 pb-16 outline-none sm:px-6 lg:px-8 lg:pt-6.5">
          {/* The shared parts fit themselves to this width, as in the app. */}
          <div className="@container/main mx-auto max-w-app">{children}</div>
        </main>
        <footer className="site-foot px-4 sm:px-6 lg:px-8 print:hidden">
          <div className="mx-auto flex max-w-app flex-wrap justify-between gap-x-8 gap-y-1 border-t border-line py-5 text-caption text-ink-3">
            {/* scripts/showcase.py looks for the first sentence on every page. */}
            <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
            <p>{dataLine(newest_filing, process.env.SHOWCASE_REFRESHED)} Made by Savya Raj.</p>
          </div>
        </footer>
      </div>
    </Page>
  );
}
