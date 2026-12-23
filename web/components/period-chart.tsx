import type { Schemas } from "@/lib/api/client";
import { barOf, depthOf, isFlow, middleOf, scaleOf, stretches } from "@/lib/chart";
import { formatRounded } from "@/lib/format";
import { type Column, newestOf, periodLabel, timeline, valueAt } from "@/lib/periods";
import { packReceipt } from "@/lib/receipt";
import { cn } from "@/lib/utils";

type Value = Schemas["MetricValue"];

/**
 * One metric over its periods, drawn by hand: bars for the amounts of a period, points on a line for
 * balances. The newest one is in the film colour. Places along the chart are in percent and strokes in
 * pixels, so it fits any width without a script and its text is never stretched.
 *
 * Every mark is a link to the filing of its value, with a receipt; the arrow keys go from one to the
 * next (lib/receipt-events.ts). The page has the same values in a table.
 */
export function PeriodChart({
  label,
  values,
  columns,
  reports,
  className,
}: {
  label: string;
  values: Value[];
  /** The periods of all metrics on the page, so that every chart has the same places. */
  columns: Column[];
  reports?: ReadonlySet<string>;
  /** The height of the plot. */
  className?: string;
}) {
  const places = timeline(columns);
  const shown = places.map((place) => valueAt(values, place));
  const newest = newestOf(values);
  const scale = scaleOf(values);
  const bars = isFlow(values);
  const width = `${100 / places.length}%`;
  const zero = `${depthOf(0, scale)}%`;
  const point = (at: number, value: Value | undefined) => ({
    x: `${middleOf(at, places.length)}%`,
    y: `${depthOf(Number(value?.value), scale)}%`,
  });

  return (
    <div>
      <svg
        role="group"
        aria-label={`${label} as a chart, ${places[0]?.label} to ${places.at(-1)?.label}`}
        className={cn("block w-full overflow-visible", className)}
      >
        <line x2="100%" y1={zero} y2={zero} className="stroke-control" shapeRendering="crispEdges" />
        {!bars &&
          stretches(shown).map(([from, to]) => {
            const [start, end] = [point(from, shown[from]), point(to, shown[to])];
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
          const { x, y } = point(at, value);
          const { top, height } = barOf(value, scale);
          const fill = cn(
            "transition-colors group-data-open/mark:fill-film group-data-twin/mark:fill-film",
            value === newest ? "fill-film" : "fill-mute",
          );
          return (
            <ChartMark
              key={places[at]?.key}
              label={label}
              value={value}
              reports={reports}
              reachable={value === newest}
            >
              <rect x={`${(100 / places.length) * at}%`} width={width} height="100%" className={COLUMN} />
              {bars ? (
                <rect
                  x={x}
                  y={`${top}%`}
                  height={`${height}%`}
                  className={cn("w-4 -translate-x-1/2 transform-fill sm:w-6", fill)}
                />
              ) : (
                <circle cx={x} cy={y} r={5} strokeWidth={2} className={cn("stroke-bg", fill)} />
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
  "fill-film/0 transition-colors group-hover/mark:fill-film/8 group-data-twin/mark:fill-film/8 group-data-open/mark:fill-film/14 group-focus-visible/mark:stroke-film";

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
      data-mark=""
      data-receipt={packReceipt({ label, value, company, here })}
      className="group/mark outline-none"
    >
      {children}
    </a>
  );
}

/** The names of the periods below the plot. A small chart on a phone has only the first and the last. */
function Places({ places, newest }: { places: Column[]; newest: Value | undefined }) {
  return (
    <div
      aria-hidden
      className="mt-1.5 grid auto-cols-fr grid-flow-col text-center text-micro text-ink-3"
    >
      {places.map(({ key, label, period, year }, at) => (
        <span
          key={key}
          className={cn(
            "whitespace-nowrap max-sm:first:justify-self-start max-sm:last:justify-self-end max-sm:not-first:not-last:invisible",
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
