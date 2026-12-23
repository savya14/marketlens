"use client"; // The choice is the visitor's, so the browser asks for the data (spec web-pages.md 2).

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { coloursOf } from "@/components/comparison-chart";
import { ComparisonFigure } from "@/components/comparison-figure";
import { CompanyPicker } from "@/components/company-picker";
import { Failure } from "@/components/failure";
import { CloseIcon } from "@/components/icons";
import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/field";
import { Panel, PanelHead } from "@/components/ui/panel";
import { ButtonSegments } from "@/components/ui/segments";
import { browserGet } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import {
  assignSlots,
  bySector,
  type Comparison,
  comparisonUrl,
  MAX_COMPARED,
  readComparison,
  type Slots,
} from "@/lib/compare";
import { cn } from "@/lib/utils";

type Answer = { key: string } & ({ data: Schemas["Comparison"] } | { error: unknown });
type Company = Pick<Schemas["CompanyItem"], "ticker" | "name" | "sector">;

export function ComparisonView({
  companies,
  metrics,
  years,
}: {
  companies: Company[];
  metrics: { metric: string; label: string }[];
  years: Record<Comparison["period"], number>;
}) {
  const known = {
    tickers: companies.map((company) => company.ticker),
    metrics: metrics.map((metric) => metric.metric),
  };
  const choice = readComparison(new URLSearchParams(useSearchParams()), known);
  const { metric, period } = choice;
  const tickers = choice.tickers.join(",");
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer>();
  const [before, setBefore] = useState<Slots>({});
  const slots = assignSlots(before, choice.tickers);
  // The answer says which question it is for, so an older one is never shown for a newer choice.
  const key = [tickers, metric, period, attempt].join("|");

  useEffect(() => {
    if (tickers === "") return;
    const stop = new AbortController();
    const query = { tickers, metric, period, years: years[period] };
    browserGet("/v1/financials/compare", { query }, stop.signal)
      .then((data) => setAnswer({ key, data }))
      .catch((error: unknown) => {
        if (!stop.signal.aborted) setAnswer({ key, error });
      });
    return () => stop.abort();
  }, [key, tickers, metric, period, years]);

  /**
   * Next keeps `useSearchParams` in step with this, without asking the server for the page, but a moment
   * later. So a change starts from the address: a quick second one must not undo the first.
   */
  function choose(change: (now: Comparison) => Partial<Comparison>) {
    const now = readComparison(new URLSearchParams(window.location.search), known);
    setBefore(slots);
    window.history.replaceState(null, "", comparisonUrl({ ...now, ...change(now) }));
  }

  const current = answer?.key === key ? answer : undefined;
  const full = choice.tickers.length >= MAX_COMPARED;
  return (
    <>
      <div className="mb-4 flex flex-wrap items-start gap-2 @4xl/main:flex-nowrap">
        <div className="flex min-w-0 flex-1 basis-full flex-wrap items-center gap-2 @4xl/main:basis-0">
          <ul aria-label="Companies compared" className="contents">
            {choice.tickers.map((ticker) => (
              <li key={ticker}>
                <Button
                  aria-label={`Remove ${ticker}`}
                  onClick={() =>
                    choose((now) => ({ tickers: now.tickers.filter((other) => other !== ticker) }))
                  }
                  className="gap-2 rounded-full pr-2.5"
                >
                  <span className={cn("size-2 rounded-full", coloursOf(slots, ticker).ground)} />
                  {ticker}
                  <CloseIcon className="size-3.5 text-ink-3" />
                </Button>
              </li>
            ))}
          </ul>
          <CompanyPicker
            label="Company"
            placeholder={full ? `${MAX_COMPARED} at most` : "Add a company"}
            companies={companies.filter(({ ticker }) => !choice.tickers.includes(ticker))}
            disabled={full}
            onChoose={(ticker) => choose((now) => ({ tickers: [...now.tickers, ticker] }))}
            className="min-w-44 flex-1 @xl/main:max-w-64"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2 @max-xl/main:w-full">
          <NativeSelect
            aria-label="Metric"
            value={metric}
            onChange={({ target }) => choose(() => ({ metric: target.value }))}
            className="w-full @xl/main:w-72"
          >
            {metrics.map((option) => (
              <option key={option.metric} value={option.metric}>
                {option.label}
              </option>
            ))}
          </NativeSelect>
          <ButtonSegments
            label="Period"
            options={{ annual: "Annual", quarterly: "Quarterly" }}
            chosen={period}
            onChoose={(next) => choose(() => ({ period: next }))}
          />
        </div>
      </div>
      <div aria-live="polite" aria-busy={tickers !== "" && current === undefined}>
        {tickers === "" && (
          <Beginning companies={companies} choose={(tickers) => choose(() => ({ tickers }))} />
        )}
        {tickers !== "" && current === undefined && (
          <Waiting
            companies={choice.tickers.length}
            label={metrics.find((option) => option.metric === metric)?.label ?? ""}
          />
        )}
        {tickers !== "" && current && "error" in current && (
          <Panel className="p-4">
            <Failure error={current.error} retry={() => setAttempt(attempt + 1)} />
          </Panel>
        )}
        {tickers !== "" && current && "data" in current && (
          <ComparisonFigure comparison={current.data} slots={slots} />
        )}
      </div>
    </>
  );
}

/** Nothing is chosen yet: a sector as a quick start. */
function Beginning({
  companies,
  choose,
}: {
  companies: Company[];
  choose: (tickers: string[]) => void;
}) {
  const sectors = bySector(companies);
  if (sectors.length === 0) return null;
  return (
    <Panel aria-labelledby="sectors" className="overflow-clip">
      <PanelHead id="sectors" title="Or begin with a sector" />
      <ul className="divide-y divide-line border-t border-line">
        {sectors.map(({ sector, tickers }) => (
          <li key={sector}>
            <button
              type="button"
              onClick={() => choose(tickers)}
              className="flex min-h-13 w-full flex-wrap items-center gap-x-3 px-4 py-2 text-left text-sm transition-colors hover:bg-band focus-visible:-outline-offset-2"
            >
              <SectorIcon sector={sector} className="text-ink-2" />
              <span className="flex-1 font-medium whitespace-nowrap">{sector}</span>
              <span className="text-ink-2 @max-xl/main:w-full @max-xl/main:pl-7">{tickers.join(", ")}</span>
            </button>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/** The shape of a comparison: its name, the plot, and a row for each company. */
function Waiting({ companies, label }: { companies: number; label: string }) {
  return (
    <div className="space-y-6">
      <span className="sr-only">Loading the figures…</span>
      <Panel aria-hidden>
        <p className="flex h-13 items-center px-4 text-lead font-medium">{label}</p>
        <Skeleton className="mr-14 mb-24 ml-16 h-64 @2xl/main:h-80" />
      </Panel>
      <Panel aria-hidden className="divide-y divide-line">
        {Array.from({ length: companies + 1 }, (_, row) => (
          <div key={row} className="flex h-15.5 items-center justify-between gap-6 px-4">
            <Skeleton className="h-3.5 w-24" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
        ))}
      </Panel>
    </div>
  );
}
