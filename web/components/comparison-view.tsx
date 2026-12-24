"use client"; // What is compared is the visitor's choice, and the page stays where it is while it changes.

import Link from "next/link";
import { type MouseEvent, useEffect, useRef, useState } from "react";

import { coloursOf, ComparisonChart } from "@/components/comparison-chart";
import { ComparisonTable } from "@/components/comparison-table";
import { CompanyPicker, type Listed } from "@/components/company-picker";
import { waitOf } from "@/components/failure";
import { CloseIcon } from "@/components/icons";
import { PERIOD_NAMES } from "@/components/key-financials";
import { PeriodChart } from "@/components/period-chart";
import { SectorIcon } from "@/components/sector-icon";
import { Skeleton } from "@/components/skeleton";
import { Grows, Swap } from "@/components/swap";
import { MoreLink } from "@/components/text-link";
import { Button, buttonStyle } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/field";
import { Panel } from "@/components/ui/panel";
import { ButtonSegments } from "@/components/ui/segments";
import { setAddress, useLastPart, useQuery } from "@/lib/address";
import { companyName } from "@/lib/company-names";
import {
  assignSlots,
  bySector,
  compared,
  type Comparison,
  comparisonQuery,
  comparisonTitle,
  DEFAULT_METRIC,
  differMuch,
  leftOut,
  MAX_COMPARED,
  readComparison,
  type Slots,
} from "@/lib/compare";
import { type Figures, loadFigures, prepareFigures, useFigures } from "@/lib/figures";
import { ALL_METRICS, METRIC_GROUPS, shortLabel } from "@/lib/metrics";
import { columnsOf } from "@/lib/periods";
import { queryWith } from "@/lib/query";
import { cn } from "@/lib/utils";

type Props = {
  companies: Listed[];
  /** What the page shows when the address says nothing. */
  start: Comparison;
  /** The figures that came with the page, by ticker: at least the metrics of the buttons for the companies of `start`. */
  inPage: Record<string, Figures>;
  /** The metrics with a button, each with the page that shows it without JavaScript. */
  metrics: { metric: string; href: string }[];
  /** Where the figures of the other companies are, if there is no API (lib/figures.ts). */
  files?: string;
  /** Every other metric, the quarters and the table: for a page that has nothing else. */
  whole?: boolean;
  /** Only the chart and its metrics: the companies are the ones of `start`. */
  small?: boolean;
  /**
   * How the address says what is shown: behind the "?", also with the metric as the last part of the path, or not at
   * all.
   */
  address: "query" | "path" | "none";
  /** What the server knows of the address. */
  query?: string;
  /** The page of comparisons, for a link to the same as a table. */
  page?: string;
  /** The accession numbers of reports with a page here, besides those that come with the figures. */
  reports?: string[];
  className?: string;
};

/** The choice in the address, or only in the memory of this part. */
function useChoice(
  start: Comparison,
  known: { tickers: string[]; metrics: string[] },
  address: Props["address"],
  asked: string | undefined,
) {
  const query = useQuery(asked);
  const part = useLastPart(start.metric);
  const [own, setOwn] = useState(start);
  if (address === "none") return [own, setOwn, []] as const;
  const metric = address === "query" ? start.metric : known.metrics.includes(part) ? part : DEFAULT_METRIC;
  const base = { ...start, metric };
  const write = (next: Comparison, path?: string) => {
    const now = path === undefined ? base : { ...base, metric: next.metric };
    setAddress((path ?? window.location.pathname) + queryWith(window.location.search, comparisonQuery(next, now)));
  };
  return [readComparison(query, known, base), write, leftOut(query, known)] as const;
}

/**
 * One metric of up to five companies over the years. Another metric or another company changes the chart in place: the
 * lines move, and the page stays where it is.
 */
export function ComparisonView({
  companies,
  start,
  inPage,
  metrics,
  files,
  whole = false,
  small = false,
  address,
  query,
  page,
  reports: others = [],
  className,
}: Props) {
  const known = {
    tickers: companies.map(({ ticker }) => ticker),
    metrics: (whole ? ALL_METRICS : metrics).map(({ metric }) => metric),
  };
  const [choice, write, dropped] = useChoice(start, known, address, query);
  const { tickers, metric, period, focus } = choice;
  const [before, setBefore] = useState<Slots>({});
  const [moved, setMoved] = useState(false);
  const [lit, setLit] = useState<string>();
  const metricRef = useRef<HTMLElement>(null);
  const [scales, setScales] = useState<"one" | "own">("one");
  const slots = assignSlots(before, tickers);

  const comes = (ticker: string) => !inPage[ticker]?.[period].some((series) => series.metric === metric);
  const loaded = useFigures(tickers.filter(comes), files);
  const figuresOf = (ticker: string) => loaded.get(ticker)?.figures ?? (comes(ticker) ? undefined : inPage[ticker]);
  const here = tickers.filter((ticker) => figuresOf(ticker) !== undefined);
  const failed = tickers.filter((ticker) => loaded.get(ticker)?.error !== undefined);
  const waiting = tickers.length > here.length + failed.length;

  const comparison = compared({ ...choice, tickers: here }, figuresOf, companies);
  const { label, series } = comparison;
  const missing = series.filter(({ values }) => values.length === 0);
  const withValues = series.filter(({ values }) => values.length > 0);
  const reports = new Set([
    ...others,
    ...here.flatMap((ticker) => figuresOf(ticker)?.reports?.map(({ accession_no }) => accession_no) ?? []),
  ]);
  const flat = differMuch(series);
  const own = flat && scales === "own";
  const nameOf = (ticker: string) => companyName(ticker, companies.find((each) => each.ticker === ticker)?.name);
  const full = tickers.length >= MAX_COMPARED;
  const near = (ticker: string) => void prepareFigures([ticker], files);

  // Each metric has its own page, and the tab says which one it is, also after a change in place.
  useEffect(() => {
    if (address === "path") document.title = document.title.replace(/^[^|]*/, `${comparisonTitle(metric)} `);
  }, [address, metric]);

  function choose(change: Partial<Comparison>, path?: string) {
    setBefore(slots);
    setMoved(true);
    setLit(undefined);
    write({ ...choice, ...change }, path);
  }

  /** The button that was pressed goes with its company: a keyboard goes on at the metric. */
  function keep(left: string[]) {
    choose({ tickers: left });
    metricRef.current?.querySelector<HTMLElement>("[aria-current]")?.focus({ preventScroll: true });
  }

  function chooseMetric(event: MouseEvent<HTMLAnchorElement>, next: string) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    choose({ metric: next }, address === "path" ? event.currentTarget.pathname : undefined);
  }

  const failure = failed.length > 0 && (
    <div className="flex flex-wrap items-center gap-3 border-l-2 border-negative py-1 pl-4 text-sm text-ink">
      <p role="alert">
        The figures of {failed.map(nameOf).join(", ")} could not be loaded.
        <Wait error={loaded.get(failed[0] ?? "")?.error} />
      </p>
      <Button onClick={() => void loadFigures(failed, files)}>Try again</Button>
    </div>
  );

  return (
    <div
      className={cn("space-y-4", className)}
      // What a next choice needs is on its way when the pointer or the focus comes here.
      onPointerEnter={() => whole && void prepareFigures(tickers, files)}
      onFocus={() => whole && void prepareFigures(tickers, files)}
    >
      <Panel aria-label="Comparison">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pt-4">
          <nav
            ref={metricRef}
            aria-label="Metric"
            className="-mx-4 flex min-w-0 gap-1.5 scroll-px-4 overflow-x-auto px-4 py-0.5 [scrollbar-width:none] @2xl/main:mx-0 @2xl/main:flex-wrap @2xl/main:px-0"
          >
            {metrics.map(({ metric: each, href }) => (
              <Link
                key={each}
                href={href}
                prefetch={false}
                data-stays=""
                aria-current={each === metric ? "true" : undefined}
                onClick={(event) => chooseMetric(event, each)}
                className={buttonStyle(
                  { variant: "soft" },
                  "shrink-0 rounded-full aria-[current]:border-film aria-[current]:bg-film-soft aria-[current]:text-film aria-[current]:[scroll-initial-target:nearest]",
                )}
              >
                {shortLabel(each)}
              </Link>
            ))}
          </nav>
          {whole && (
            <div className="ml-auto flex items-center gap-2 noscript:hidden @max-xl/main:w-full">
              <NativeSelect
                aria-label="Another metric"
                // The one that a button beside it names already is not said twice.
                value={metrics.some((each) => each.metric === metric) ? "" : metric}
                onChange={({ target }) => choose({ metric: target.value })}
                className="min-w-0 flex-1 @xl/main:w-56"
              >
                <option value="" disabled>
                  All metrics
                </option>
                {METRIC_GROUPS.map(({ name, metrics: members }) => (
                  <optgroup key={name} label={name}>
                    {members.map((option) => (
                      <option key={option.metric} value={option.metric}>
                        {option.short}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </NativeSelect>
              <ButtonSegments
                label="Period"
                options={PERIOD_NAMES}
                chosen={period}
                onChoose={(next) => choose({ period: next })}
              />
            </div>
          )}
        </div>

        {!small && (
          <Grows className="mt-3 flex min-h-11 flex-wrap items-center gap-2 px-4">
            <ul aria-label="Companies compared" className="contents">
              {tickers.map((ticker) => (
                <li key={ticker} className={cn(moved && "arrives")}>
                  <Button
                    aria-label={`Remove ${nameOf(ticker)}`}
                    aria-busy={!here.includes(ticker) && !failed.includes(ticker)}
                    title="Remove it"
                    onClick={() => keep(tickers.filter((other) => other !== ticker))}
                    // Not when it comes under a pointer that rests, as after the one before it was removed.
                    onPointerMove={() => setLit(ticker)}
                    onPointerLeave={() => setLit(undefined)}
                    onFocus={() => setLit(ticker)}
                    onBlur={() => setLit(undefined)}
                    className={cn("gap-2 rounded-full pr-2.5", focus === ticker && "border-ink-2 font-semibold")}
                  >
                    <span
                      className={cn(
                        "size-2.5 rounded-full transition-opacity",
                        coloursOf(slots, ticker).ground,
                        !here.includes(ticker) && "opacity-30",
                      )}
                    />
                    {nameOf(ticker)}
                    <CloseIcon className="size-3.5 text-ink-3" />
                  </Button>
                </li>
              ))}
            </ul>
            {!full && (
              <CompanyPicker
                label="Company"
                placeholder="Add a company"
                companies={companies}
                without={tickers}
                onChoose={(ticker) => choose({ tickers: [...tickers, ticker] })}
                onNear={near}
                className="w-52 noscript:hidden"
              />
            )}
            {tickers.length > 1 && (
              <Button variant="quiet" onClick={() => keep([])} className="noscript:hidden">
                Remove all
              </Button>
            )}
            {full && (
              <p className="text-caption text-ink-2 noscript:hidden">
                Five at most, so that each line can be read. Remove one to add another.
              </p>
            )}
            {flat && (
              <ButtonSegments
                label="Scale"
                options={{ one: "One scale", own: "Own scale for each" }}
                chosen={scales}
                onChoose={setScales}
                className="ml-auto noscript:hidden"
              />
            )}
          </Grows>
        )}

        <figure aria-busy={waiting} className="px-4 pt-6 pb-4">
          <Swap name={tickers.length === 0 ? "none" : own ? "own" : "one"} how="flat">
            {tickers.length === 0 ? (
              <Beginning companies={companies} choose={(next) => choose({ tickers: next })} />
            ) : withValues.length === 0 ? (
              waiting ? (
                <>
                  <span className="sr-only">Loading the figures…</span>
                  <Skeleton className="mr-14 mb-8 ml-14 h-64 @xl/main:h-88" />
                </>
              ) : (
                <div className="flex h-72 items-center justify-center text-sm text-ink-2 @xl/main:h-96">
                  {failure}
                  {!failure && missing.length > 0 && (
                    <p>None of these companies has this metric in our data. Choose another one.</p>
                  )}
                </div>
              )
            ) : own ? (
              <div className="grid gap-x-10 gap-y-7 @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
                {withValues.map(({ ticker, values }) => (
                  <div
                    key={ticker}
                    onPointerEnter={() => setLit(ticker)}
                    onPointerLeave={() => setLit(undefined)}
                    className={cn("transition-opacity", lit !== undefined && lit !== ticker && "opacity-40")}
                  >
                    <p className="mb-3 flex items-center gap-2 text-sm font-medium">
                      <span className={cn("size-2.5 shrink-0 rounded-full", coloursOf(slots, ticker).ground)} />
                      <span className="truncate">{nameOf(ticker)}</span>
                    </p>
                    <PeriodChart
                      axis
                      label={label}
                      company={{ ticker, name: nameOf(ticker) }}
                      values={values}
                      columns={columnsOf(series.map(({ values: all }) => all))}
                      reports={reports}
                      className="h-32"
                    />
                  </div>
                ))}
              </div>
            ) : (
              <ComparisonChart
                comparison={{ ...comparison, series: withValues }}
                // One that was removed keeps its colour while it fades.
                slots={{ ...before, ...slots }}
                reports={reports}
                lit={lit}
                onLit={setLit}
                focus={focus}
                moved={moved}
                className={small ? "@xl/plot:h-72" : "@xl/plot:h-88"}
              />
            )}
          </Swap>
          <figcaption className="mt-4 space-y-1 text-caption text-pretty text-ink-2">
            {own && <p>Each company has its own scale: compare the shapes, not the heights.</p>}
            {dropped.length > 0 && <p className="text-note">{dropped.join(" ")}</p>}
            {withValues.length > 1 && (
              <p>Fiscal years end on different days, so the same year is not the same twelve months.</p>
            )}
            {missing.length > 0 && <p>Not in our data: {missing.map(({ ticker }) => nameOf(ticker)).join(", ")}.</p>}
            {page && (
              <MoreLink
                href={page + queryWith("", comparisonQuery(choice, { tickers: [], metric: DEFAULT_METRIC, period: "annual" }))}
                className="text-caption"
              >
                The same as a table, with all 18 metrics
              </MoreLink>
            )}
          </figcaption>
          {withValues.length > 0 && failure && <div className="mt-3">{failure}</div>}
        </figure>
      </Panel>
      {whole && withValues.length > 0 && (
        <Panel aria-label={`${label} as a table`} className="overflow-clip">
          <ComparisonTable comparison={comparison} slots={slots} reports={reports} />
        </Panel>
      )}
    </div>
  );
}

/** For a visitor over the limit of the API. */
function Wait({ error }: { error: unknown }) {
  const seconds = waitOf(error);
  return seconds === null ? null : ` Too many requests from your address: try again in ${seconds} s.`;
}

/** Nothing is chosen: a sector as a quick start. */
function Beginning({ companies, choose }: { companies: Listed[]; choose: (tickers: string[]) => void }) {
  return (
    <div className="min-h-72 @xl/main:min-h-96">
      <p className="text-sm text-ink-2">Add a company above, or begin with a sector:</p>
      <ul className="mt-3 flex flex-wrap gap-2">
        {bySector(companies).map(({ sector, tickers }) => (
          <li key={sector}>
            <Button variant="soft" onClick={() => choose(tickers)} className="rounded-full">
              <SectorIcon sector={sector} className="text-ink-2" />
              {sector}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
