"use client"; // Another figure is the visitor's choice, and the towers are built again for it.

import Link from "next/link";
import { useState } from "react";

import { CompanyTile } from "@/components/company-logo";
import { ValueCell } from "@/components/financials-table";
import { buttonStyle } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";
import { formatRounded } from "@/lib/format";
import { labelOf, sentenceOf, shortLabel } from "@/lib/metrics";
import { periodLabel } from "@/lib/periods";
import { cn } from "@/lib/utils";

import { floorOf, type Stand } from "../lib/sector-page";
import { SkylineDrawing } from "./drawings/skyline";

/**
 * The companies of a sector as towers, and the same as a list with every value. The one that is pointed at in the
 * drawing is marked in the list, and the other way round (lib/point.ts).
 */
export function SectorStage({
  stands,
  company,
  reports = [],
}: {
  /** For each figure who stands there, the largest first. */
  stands: { metric: string; of: Stand[]; older: { name: string; year: string }[] }[];
  /** Whose years they are, if it is one company. */
  company?: string;
  reports?: string[];
}) {
  const [metric, choose] = useState(stands[0]?.metric ?? "");
  const { of: shown = [], older = [] } = stands.find((each) => each.metric === metric) ?? {};
  const known = new Set(reports);
  const label = labelOf(metric);
  const sizes = shown.map(({ value }) => Number(value.value)); // only to place shapes
  const every = floorOf(Math.max(...sizes, 0));
  const unit = shown[0]?.value.unit ?? "USD";
  return (
    <Panel aria-labelledby="stage" data-enters="" data-stage="" className="overflow-clip">
      <div className="px-4 pt-4">
        <h2 id="stage" className="text-lead font-medium">
          {company ? `${company}, year by year` : "Side by side"}
        </h2>
        <p className="mt-0.5 text-sm text-pretty text-ink-2">
          {shortLabel(metric)}. {sentenceOf(label)}
        </p>
        <div
          role="group"
          aria-label="Figure"
          className="-mx-4 mt-3 flex gap-1.5 overflow-x-auto px-4 py-0.5 [scrollbar-width:none] noscript:hidden print:hidden @2xl/main:flex-wrap"
        >
          {stands.map(({ metric: each }) => (
            <button
              key={each}
              type="button"
              aria-pressed={each === metric}
              onClick={() => choose(each)}
              className={buttonStyle(
                { variant: "soft" },
                "shrink-0 rounded-full aria-pressed:border-film aria-pressed:bg-film-soft aria-pressed:text-film",
              )}
            >
              {shortLabel(each)}
            </button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] @4xl/main:grid-cols-[minmax(0,1.35fr)_minmax(20rem,1fr)]">
        <div className="flex flex-col">
          {/* Another figure is another drawing: it is built from the ground again. */}
          <div key={metric} className="contents [&>.drawing]:min-h-80 [&>.drawing]:flex-1 @4xl/main:[&>.drawing]:min-h-104">
            <SkylineDrawing
              every={every}
              towers={shown.map(({ key, short, name, value }, at) => ({
                key,
                short,
                name: `${name} · ${formatRounded(value.value, value.unit)}`,
                size: sizes[at] ?? 0,
              }))}
            />
          </div>
          <p className="px-4 pb-4 text-center text-micro text-ink-3">
            The lines are {formatRounded(String(every), unit).replace(".0 ", " ")} apart.
          </p>
        </div>
        <div className="self-center border-line pb-3 @max-4xl/main:border-t @max-4xl/main:pt-1 @4xl/main:py-4 @4xl/main:pr-3">
          <ol
            aria-label={`${shortLabel(metric)}, ${company ? "the newest year" : "the largest"} first`}
          >
            {shown.map(({ key, name, ticker, value }, at) => (
              <li
                key={key}
                data-points={key}
                className={cn(
                  "relative flex items-center gap-3 px-4 transition-colors data-on:bg-film-soft @4xl/main:rounded-row",
                  shown.length > 7 ? "py-1.75" : "py-2.5",
                )}
              >
                {ticker && (
                  <span aria-hidden className="w-5 font-mono text-micro text-ink-3">
                    {String(at + 1).padStart(2, "0")}
                  </span>
                )}
                {ticker && <CompanyTile ticker={ticker} name={name} className="size-7" />}
                {/* The year stands beside the name, and below it where the row is narrow. */}
                <span className="flex min-w-0 flex-1 flex-col text-sm font-medium @lg/main:flex-row @lg/main:items-center @lg/main:gap-3">
                  {ticker ? (
                    <Link
                      href={`/companies/${ticker}`}
                      prefetch={false}
                      data-name={ticker}
                      className="inline-flex min-h-6 items-center transition-colors hover:text-film"
                    >
                      {name}
                    </Link>
                  ) : (
                    name
                  )}
                  {ticker && (
                    <span className="text-micro font-normal text-ink-3 @lg/main:ml-auto">
                      {periodLabel(value.fiscal_year, value.fiscal_period)}
                    </span>
                  )}
                </span>
                <span className="min-w-22 text-right text-sm font-medium">
                  <ValueCell value={value} label={label} company={company ?? name} reports={known}>
                    {formatRounded(value.value, value.unit)}
                  </ValueCell>
                </span>
              </li>
            ))}
          </ol>
          {older.map(({ name, year }) => (
            <p key={name} className="px-4 pt-2 text-micro text-pretty text-ink-3">
              {name} is not in this order: its newest figure here is from {year}.
            </p>
          ))}
        </div>
      </div>
    </Panel>
  );
}
