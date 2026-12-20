"use client"; // The choice is the visitor's, so the browser asks for the data (spec web-pages.md 2).

import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ComparisonTable } from "@/components/comparison-table";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/field";
import { browserGet, explain } from "@/lib/api/browser";
import type { Schemas } from "@/lib/api/client";
import { type Comparison, comparisonUrl, MAX_COMPARED, readComparison } from "@/lib/compare";

type Answer = { key: string } & ({ data: Schemas["Comparison"] } | { error: string });

export function ComparisonView({
  companies,
  metrics,
  years,
}: {
  companies: { ticker: string; name: string | null }[];
  metrics: { metric: string; label: string }[];
  years: Record<Comparison["period"], number>;
}) {
  const choice = readComparison(new URLSearchParams(useSearchParams()), {
    tickers: companies.map((company) => company.ticker),
    metrics: metrics.map((metric) => metric.metric),
  });
  const { metric, period } = choice;
  const tickers = choice.tickers.join(",");
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer>();
  // The answer says which question it is for, so an older one is never shown for a newer choice.
  const key = [tickers, metric, period, attempt].join("|");

  useEffect(() => {
    if (tickers === "") return;
    const stop = new AbortController();
    const query = { tickers, metric, period, years: years[period] };
    browserGet("/v1/financials/compare", { query }, stop.signal)
      .then((data) => setAnswer({ key, data }))
      .catch((error: unknown) => {
        if (!stop.signal.aborted) setAnswer({ key, error: explain(error) });
      });
    return () => stop.abort();
  }, [key, tickers, metric, period, years]);

  /** Next keeps `useSearchParams` in step with this, without asking the server for the page. */
  function choose(change: Partial<Comparison>) {
    window.history.replaceState(null, "", comparisonUrl({ ...choice, ...change }));
  }

  const current = answer?.key === key ? answer : undefined;
  return (
    <>
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <label className="text-sm">
          Company
          <NativeSelect
            value=""
            disabled={choice.tickers.length >= MAX_COMPARED}
            onChange={(event) => choose({ tickers: [...choice.tickers, event.target.value] })}
            className="mt-1"
          >
            <option value="">
              {choice.tickers.length >= MAX_COMPARED ? `${MAX_COMPARED} at most` : "Add a company"}
            </option>
            {companies
              .filter((company) => !choice.tickers.includes(company.ticker))
              .map((company) => (
                <option key={company.ticker} value={company.ticker}>
                  {company.ticker} {company.name}
                </option>
              ))}
          </NativeSelect>
        </label>
        <label className="text-sm">
          Metric
          <NativeSelect
            value={metric}
            onChange={(event) => choose({ metric: event.target.value })}
            className="mt-1"
          >
            {metrics.map((option) => (
              <option key={option.metric} value={option.metric}>
                {option.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="text-sm">
          Period
          <NativeSelect
            value={period}
            onChange={(event) =>
              choose({ period: event.target.value === "quarterly" ? "quarterly" : "annual" })
            }
            className="mt-1"
          >
            <option value="annual">Annual, {years.annual} years</option>
            <option value="quarterly">Quarterly, {years.quarterly} years</option>
          </NativeSelect>
        </label>
      </div>
      <ul aria-label="Companies compared" className="mb-8 flex flex-wrap gap-2">
        {choice.tickers.map((ticker) => (
          <li key={ticker}>
            <Button
              aria-label={`Remove ${ticker}`}
              onClick={() => choose({ tickers: choice.tickers.filter((other) => other !== ticker) })}
            >
              {ticker} <span aria-hidden className="ml-2 text-muted-foreground">×</span>
            </Button>
          </li>
        ))}
      </ul>
      <div aria-live="polite" aria-busy={tickers !== "" && current === undefined}>
        {tickers === "" && (
          <p className="text-muted-foreground">Add up to {MAX_COMPARED} companies to compare.</p>
        )}
        {tickers !== "" && current === undefined && (
          <p className="text-muted-foreground">Loading the figures of {tickers}…</p>
        )}
        {tickers !== "" && current && "error" in current && (
          <>
            <p className="mb-3">{current.error}</p>
            <Button onClick={() => setAttempt(attempt + 1)}>Try again</Button>
          </>
        )}
        {tickers !== "" && current && "data" in current && (
          <ComparisonTable comparison={current.data} />
        )}
      </div>
    </>
  );
}
