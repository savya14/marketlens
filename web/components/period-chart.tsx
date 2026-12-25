"use client"; // The bars and the points move to their new places when the metric changes.

import { useId } from "react";

import type { Schemas } from "@/lib/api/client";
import {
  barOf,
  depthOf,
  isFlow,
  middleOf,
  roundScale,
  type Scale,
  scaleOf,
  stretches,
} from "@/lib/chart";
import { formatRounded, formatTick } from "@/lib/format";
import { type Places as At, useGlide } from "@/lib/glide";
import { type Column, newestOf, periodLabel, timeline, valueAt } from "@/lib/periods";
import { packReceipt } from "@/lib/receipt";
import { cn } from "@/lib/utils";

type Value = Schemas["MetricValue"];

/**
 * One metric over its periods, drawn by hand: bars for the amounts of a period, points on a line for balances. The
 * older ones are stacks of sheets, the newest is solid and in the film colour, like the line under the lens; so is
 * every other one while its receipt is open. Places along the chart are in percent and strokes in pixels, so it fits
 * any width without a script and its text is never stretched.
 *
 * Every mark is a link to the filing of its value, with a receipt; the arrow keys go from one to the
 * next (lib/receipt-events.ts). The page has the same values in a table.
 */
export function PeriodChart({
  label,
  company,
  values,
  columns,
  reports,
  axis = false,
  className,
}: {
  label: string;
  /** Whose chart it is, on a page with several companies. */
  company?: { ticker: string; name: string | null };
  values: Value[];
  /** The periods of all metrics on the page, so that every chart has the same places. */
  columns: Column[];
  reports?: ReadonlySet<string>;
  /** For a large chart: lines at round numbers with their labels, and the name of every period. */
  axis?: boolean;
  /** The height of the plot. */
  className?: string;
}) {
  const sheets = useId();
  const places = timeline(columns);
  const shown = places.map((place) => valueAt(values, place));
  const newest = newestOf(values);
  const scale = axis ? roundScale(values) : { ...scaleOf(values), ticks: [] };
  const bars = isFlow(values);
  const width = `${100 / places.length}%`;
  const now = useGlide({
    zero: depthOf(0, scale),
    ...Object.fromEntries(scale.ticks.map((tick, index) => [`tick ${index}`, depthOf(tick, scale)])),
    ...Object.fromEntries(
      shown.flatMap((value, at) => {
        const key = places[at]?.key;
        if (value === undefined) return [];
        if (!bars) return [[`point ${key}`, depthOf(Number(value.value), scale)]];
        const { top, height } = barOf(value, scale);
        return [
          [`top ${key}`, top],
          [`height ${key}`, height],
        ];
      }),
    ),
  });
  const zero = `${now.zero}%`;
  const point = (at: number) => ({
    x: `${middleOf(at, places.length)}%`,
    y: `${now[`point ${places[at]?.key}`]}%`,
  });

  return (
    <div className={cn("@container/chart", axis && "pl-12 sm:pl-14")}>
      <svg
        role="group"
        aria-label={`${label}${company ? ` of ${company.ticker}` : ""} as a chart, ${places[0]?.label} to ${places.at(-1)?.label}`}
        className={cn("block w-full overflow-visible", className)}
      >
        <pattern id={sheets} width="8" height="4" patternUnits="userSpaceOnUse">
          <rect width="8" height="3" className="fill-mute" shapeRendering="crispEdges" />
        </pattern>
        <GridLines scale={scale} unit={newest?.unit ?? ""} at={now} />
        <line x2="100%" y1={zero} y2={zero} className="stroke-control" shapeRendering="crispEdges" />
        {!bars &&
          stretches(shown).map(([from, to]) => {
            const [start, end] = [point(from), point(to)];
            return (
              <line
                key={from}
                x1={start.x}
                y1={start.y}
                x2={end.x}
                y2={end.y}
                strokeWidth={2}
                className="stroke-mute"
              />
            );
          })}
        {shown.map((value, at) => {
          if (value === undefined) return null;
          const { x, y } = point(at);
          const bar = {
            x,
            y: `${now[`top ${places[at]?.key}`]}%`,
            height: `${now[`height ${places[at]?.key}`]}%`,
            style: { width: `min(${46 / places.length}%, 2.5rem)` },
          };
          const lit = cn(
            "-translate-x-1/2 fill-film transition-opacity transform-fill",
            value !== newest && "opacity-0 group-data-open/mark:opacity-100 group-data-twin/mark:opacity-100",
          );
          return (
            <ChartMark
              key={places[at]?.key}
              label={label}
              value={value}
              company={company && (company.name ?? company.ticker)}
              reports={reports}
              reachable={value === newest}
            >
              <rect x={`${(100 / places.length) * at}%`} width={width} height="100%" className={COLUMN} />
              {/* Where its small label stands: over the bar or the point, whatever part of the column is pointed at. */}
              <rect
                data-spot=""
                {...bar}
                {...(bars ? {} : { y, height: 1 })}
                className="pointer-events-none -translate-x-1/2 fill-film/0 transform-fill"
              />
              {bars ? (
                <>
                  {value !== newest && (
                    <rect {...bar} fill={`url(#${sheets})`} className="-translate-x-1/2 transform-fill" />
                  )}
                  <rect {...bar} className={lit} />
                </>
              ) : (
                <circle
                  cx={x}
                  cy={y}
                  r={4.5}
                  strokeWidth={2}
                  className={cn(
                    "transition-colors group-data-open/mark:fill-film group-data-open/mark:stroke-film group-data-twin/mark:fill-film group-data-twin/mark:stroke-film",
                    value === newest ? "fill-film stroke-film" : "fill-bg stroke-mute",
                  )}
                />
              )}
            </ChartMark>
          );
        })}
      </svg>
      <Places places={places} newest={newest} />
    </div>
  );
}

/** The part of the plot that belongs to one period: what the pointer hits, and what is lit. */
export const COLUMN =
  "fill-film/0 transition-colors group-hover/mark:fill-film/8 group-data-twin/mark:fill-film/8 group-data-open/mark:fill-film/14 group-focus-visible/mark:stroke-film group-focus-visible/mark:stroke-2";

/** A value in a chart. Only one mark of a chart is on the way of the Tab key; arrows reach the others. */
export function ChartMark({
  label,
  value,
  company,
  reports,
  reachable,
  children,
}: {
  label: string;
  value: Value;
  /** Whose value it is, where a chart has several companies. */
  company?: string;
  reports?: ReadonlySet<string>;
  reachable: boolean;
  children: React.ReactNode;
}) {
  const { source_accession, fiscal_year, fiscal_period } = value;
  const here = reports?.has(source_accession) ? `/filings/${source_accession}` : undefined;
  const period = periodLabel(fiscal_year, fiscal_period);
  return (
    <a
      href={value.source_url}
      target="_blank"
      rel="noreferrer"
      aria-label={`${company ?? label} ${period}: ${formatRounded(value.value, value.unit)}`}
      tabIndex={reachable ? 0 : -1}
      data-mark={`${fiscal_year} ${fiscal_period}`}
      data-receipt={packReceipt({ label, value, company, here })}
      className="group/mark outline-none"
    >
      {children}
    </a>
  );
}

/** The round numbers of the plot, with their labels in the room at its left. */
export function GridLines({
  scale,
  unit,
  at,
  moved = false,
  end = "100%",
}: {
  scale: Scale & { ticks: number[] };
  unit: string;
  /** Where the lines are now: they glide to the next scale. */
  at: At;
  moved?: boolean;
  /** Where the lines stop, when something stands beside them. */
  end?: string;
}) {
  return (
    <g aria-hidden>
      {scale.ticks.map((tick, index) => {
        const y = `${at[`tick ${index}`]}%`;
        const label = formatTick(tick, unit);
        return (
          <g key={index}>
            <line x2={end} y1={y} y2={y} className="stroke-line" shapeRendering="crispEdges" />
            <text
              key={label}
              x={-10}
              y={y}
              textAnchor="end"
              dominantBaseline="central"
              className={cn("fill-ink-3 font-mono text-axis", moved && "arrives")}
            >
              {label}
            </text>
          </g>
        );
      })}
    </g>
  );
}

/** The names of the periods below the plot. Where they do not fit, only the first and the last. */
export function Places({ places, newest }: { places: Column[]; newest?: Value }) {
  const years = places[0]?.period === "FY";
  return (
    <div
      aria-hidden
      className="mt-1.5 grid auto-cols-fr grid-flow-col text-center font-mono text-axis text-ink-3"
    >
      {places.map(({ key, label, period, year }, at) => (
        <span
          key={key}
          className={cn(
            "whitespace-nowrap @max-[6rem]/chart:first:invisible",
            years &&
              (places.length > 5
                ? "@max-[21rem]/chart:first:justify-self-start @max-[21rem]/chart:last:justify-self-end @max-[21rem]/chart:not-first:not-last:invisible"
                : "@max-[15rem]/chart:first:justify-self-start @max-[15rem]/chart:last:justify-self-end @max-[15rem]/chart:not-first:not-last:invisible"),
            newest?.fiscal_year === year && newest.fiscal_period === period && "text-ink",
          )}
        >
          {period === "FY" ? label : period}
          {period !== "FY" && (at === 0 || period === "Q1") && <span className="block">FY{year}</span>}
        </span>
      ))}
    </div>
  );
}
