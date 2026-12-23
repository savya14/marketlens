"use client"; // It searches while the visitor types, and copies the command.

import { useRouter } from "next/navigation";
import { useState } from "react";

import { CompanyPicker, type Listed } from "@/components/company-picker";
import { CopyIconButton } from "@/components/copy-button";
import { cn } from "@/lib/utils";

import { panelOf, TabList } from "./tab-list";

const TABS = [
  { name: "search", content: "Look up a company" },
  { name: "install", content: "Install" },
] as const;

/**
 * The main action of the start page: the search over the companies of this site, or the command that installs the
 * whole app. The companies come with the page, because the showcase has no API to ask.
 */
export function HeroPill({ companies, command }: { companies: Listed[]; command: string }) {
  const router = useRouter();
  const [tab, setTab] = useState<(typeof TABS)[number]["name"]>("search");
  return (
    <div className="mx-auto w-full max-w-135 noscript:hidden">
      <TabList
        id="pill"
        label="What to do"
        tabs={[...TABS]}
        chosen={tab}
        onChoose={setTab}
        className="mb-2 flex justify-center gap-1"
        tabClassName="hero-tab h-6 rounded-control px-2.5 text-micro font-medium pointer-coarse:h-8"
      />
      <div className="hero-pill rounded-panel bg-card text-ink">
        <div {...panelOf("pill", "search")} hidden={tab !== "search"}>
          <CompanyPicker
            companies={companies}
            label="Find a company"
            placeholder={`Company or ticker, like ${companies.at(-1)?.ticker}`}
            none={`This site has ${companies.length} companies, and the full app has 50.`}
            onChoose={(ticker) => router.push(`/companies/${ticker}`)}
            className="text-left"
            inputClassName="h-13 border-transparent bg-transparent pl-11 text-base hover:border-transparent focus-visible:-outline-offset-2 pointer-coarse:h-13"
          />
        </div>
        <div
          {...panelOf("pill", "install")}
          hidden={tab !== "install"}
          className={cn("h-13 items-center gap-2 pr-1.5 pl-4", tab === "install" && "flex")}
        >
          <span aria-hidden className="font-mono text-caption font-semibold text-film">
            $
          </span>
          {/* It can be scrolled, so the keyboard must reach it. */}
          <code
            tabIndex={0}
            className="hero-command flex-1 overflow-x-auto text-left font-mono text-caption font-medium whitespace-nowrap text-ink"
          >
            {command}
          </code>
          <CopyIconButton text={command} label="Copy the command" />
        </div>
      </div>
    </div>
  );
}
