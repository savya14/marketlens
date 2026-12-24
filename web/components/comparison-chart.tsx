"use client"; // The lines move when something else is compared, and one stands out while it is pointed at.

import { ChartMark, GridLines, Places } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { depthOf, middleOf, roundScale, shares, spread, stretches } from "@/lib/chart";
import type { Slots } from "@/lib/compare";
import { useGlide } from "@/lib/glide";
import { useLeaving } from "@/lib/leaving";
import { columnsOf, timeline, valueAt } from "@/lib/periods";
import { cn } from "@/lib/utils";

/** Whole class names, because Tailwind reads them from this file. */
export const SERIES = [
  { stroke: "stroke-series-1", fill: "fill-series-1", ground: "bg-series-1" },
  { stroke: "stroke-series-2", fill: "fill-series-2", ground: "bg-series-2" },
  { stroke: "stroke-series-3", fill: "fill-series-3", ground: "bg-series-3" },
  { stroke: "stroke-series-4", fill: "fill-series-4", ground: "bg-series-4" },
  { stroke: "stroke-series-5", fill: "fill-series-5", ground: "bg-series-5" },
] as const;

export const coloursOf = (slots: Slots, ticker: string) => SERIES[slots[ticker] ?? 0] ?? SERIES[0];

/** The tickers of a low plot, and the names of a high one: the room for a line of text, in percent of its height. */
const TEXTS = [
  { of: "ticker", gap: 6.5, className: "@xl/plot:hidden" },
  { of: "name", gap: 5, className: "@max-xl/plot:hidden" },
] as const;
/** How wide the way from the last period to a name is, in pixels. */
const WAY = 18;

type Series = Schemas["CompanySeries"];

/**
 * One metric of several companies, as a line for each. A line is named at its end and not in a legend: a thin way in its
 * colour leads there from its last point, also when that is of an earlier year. The grid ends where the names begin. Points are links
 * with receipts, like everywhere; the column of a period is divided between them, so the pointer finds the nearest one,
 * and its line stands out. What changes moves to its new place: the points, the names and the axis.
 */
export function ComparisonChart({
  comparison: { label, series, unit },
  slots,
  reports,
  lit,
  onLit,
  focus,
  moved = false,
  className,
}: {
  comparison: Schemas["Comparison"];
  slots: Slots;
  reports?: ReadonlySet<string>;
  /** The company that is pointed at; the others step back. */
  lit?: string;
  onLit?: (ticker: string | undefined) => void;
  /** The company that the visitor came from: its line is stronger. */
  focus?: string;
  /** Something was changed since the page was opened. Before that, everything stands where it is. */
  moved?: boolean;
  /** The height of the plot. */
  className?: string;
}) {
  const places = timeline(columnsOf(series.map(({ values }) => values)));
  const scale = roundScale(series.flatMap(({ values }) => values));
  const linesOf = (from: Series[]) =>
    from
      .map(({ ticker, name, values }) => {
        const shown = places.map((place) => valueAt(values, place));
        const depths = shown.map((value) => value && depthOf(Number(value.value), scale));
        return { ticker, name: name ?? ticker, shown, depths, last: depths.findLastIndex((depth) => depth !== undefined) };
      })
      .filter(({ last }) => last !== -1);
  const lines = linesOf(series);
  const left = linesOf(useLeaving(series, ({ ticker }) => ticker));
  const areas = places.map((_, at) => shares(lines.map(({ depths }) => depths[at])));
  const ends = lines.map(({ depths, last }) => depths[last] ?? 0);

  const at = useGlide({
    zero: depthOf(0, scale),
    ...Object.fromEntries(scale.ticks.map((tick, index) => [`tick ${index}`, depthOf(tick, scale)])),
    ...Object.fromEntries(places.map(({ key }, index) => [`x ${key}`, middleOf(index, places.length)])),
    ...Object.fromEntries(
      [...left, ...lines].flatMap(({ ticker, depths }) =>
        places.flatMap(({ key }, index) =>
          depths[index] === undefined ? [] : [[`${ticker} ${key}`, depths[index]] as const],
        ),
      ),
    ),
    ...Object.fromEntries(
      TEXTS.flatMap(({ of, gap }) => {
        const labels = spread(ends, gap);
        return lines.map(({ ticker }, index) => [`${of} ${ticker}`, labels[index] ?? 0] as const);
      }),
    ),
  });
  const x = (index: number) => `${at[`x ${places[index]?.key}`]}%`;
  const y = (ticker: string, index: number) => `${at[`${ticker} ${places[index]?.key}`]}%`;
  const end = x(places.length - 1);
  // Room for the way and the longest name; a narrow plot has the tickers. Half of the last period lies in it already.
  const room = `${Math.min(Math.max(...lines.map(({ name }) => name.length), 4) * 0.46 + 1.75, 13)}rem`;

  const drawing = (line: (typeof lines)[number], gone = false) => {
    const { ticker, name, shown, last } = line;
    const colours = coloursOf(slots, ticker);
    const back = lit !== undefined && lit !== ticker;
    const strong = focus === ticker;
    const from = at[`${ticker} ${places[last]?.key}`] ?? 0;
    return (
      <g
        key={ticker}
        className={cn("transition-opacity", back && "opacity-25", gone && "opacity-0 starting:opacity-100")}
      >
        <g className={cn(moved && !gone && "line-draws")}>
          {stretches(shown).map(([start, stop]) => (
            <line
              key={start}
              x1={x(start)}
              y1={y(ticker, start)}
              x2={x(stop)}
              y2={y(ticker, stop)}
              strokeWidth={strong ? 3.5 : 2}
              strokeLinecap="round"
              className={colours.stroke}
            />
          ))}
          {last < places.length - 1 && (
            // This company's newest year is an older one: the way to its name begins there.
            <line x1={x(last)} y1={`${from}%`} x2={end} y2={`${from}%`} strokeOpacity={0.5} className={colours.stroke} />
          )}
        </g>
        {!gone && (
          // Nested pictures, so that their sides are in pixels while their height is the plot's.
          <g onPointerEnter={() => onLit?.(ticker)} onPointerLeave={() => onLit?.(undefined)}>
            {TEXTS.map(({ of, className }) => {
              const to = at[`${of} ${ticker}`] ?? from;
              return (
                <svg key={of} x={end} width={WAY} height="100%" className={cn("overflow-visible", className)}>
                  <svg width={WAY} height="100%" viewBox={`0 0 ${WAY} 100`} preserveAspectRatio="none" className="overflow-visible">
                    <path
                      d={`M0 ${from}C${WAY * 0.6} ${from} ${WAY * 0.4} ${to} ${WAY} ${to}`}
                      fill="none"
                      vectorEffect="non-scaling-stroke"
                      strokeOpacity={0.5}
                      className={colours.stroke}
                    />
                  </svg>
                  <text
                    data-name-of={ticker}
                    x={WAY + 5}
                    y={`${to}%`}
                    dominantBaseline="central"
                    className={cn("fill-ink text-micro", strong ? "font-bold" : "font-medium")}
                  >
                    {of === "ticker" ? ticker : name}
                  </text>
                </svg>
              );
            })}
          </g>
        )}
      </g>
    );
  };

  return (
    <div className="@container/plot" style={{ "--room": room, "--halves": places.length * 2 } as React.CSSProperties}>
      <div className="comparison-plot @container/chart">
        <svg
          role="group"
          aria-label={`${label} of ${lines.map(({ name }) => name).join(", ")} as a chart, ${places[0]?.label} to ${places.at(-1)?.label}`}
          className={cn("block h-64 w-full overflow-visible @xl/plot:h-80", className)}
        >
          <GridLines scale={scale} unit={unit} at={at} moved={moved} end={end} />
          <line x2={end} y1={`${at.zero}%`} y2={`${at.zero}%`} className="stroke-control" shapeRendering="crispEdges" />
          <g aria-hidden>
            {left.map((line) => drawing(line, true))}
            {lines.map((line) => drawing(line))}
          </g>
          {lines.map(({ ticker, name, shown }, line) => (
            <g
              key={ticker}
              data-line={ticker}
              onPointerEnter={() => onLit?.(ticker)}
              onPointerLeave={() => onLit?.(undefined)}
              onFocus={() => onLit?.(ticker)}
              onBlur={() => onLit?.(undefined)}
              className={cn("transition-opacity", lit !== undefined && lit !== ticker && "opacity-25")}
            >
              {shown.map((value, index) => {
                if (value === undefined) return null;
                const area = areas[index]?.[line];
                const newest = line === 0 && !shown.slice(index + 1).some(Boolean);
                return (
                  <ChartMark
                    key={places[index]?.key}
                    label={label}
                    value={value}
                    company={name}
                    reports={reports}
                    reachable={newest}
                  >
                    <rect
                      x={`${(100 / places.length) * index}%`}
                      y={`${area?.top}%`}
                      width={`${100 / places.length}%`}
                      height={`${area?.height}%`}
                      className="fill-film/0"
                    />
                    <circle
                      data-spot=""
                      cx={x(index)}
                      cy={y(ticker, index)}
                      r={(index === shown.findLastIndex(Boolean) ? 4.5 : 3.5) + (focus === ticker ? 1 : 0)}
                      strokeWidth={2}
                      className={cn(
                        "origin-center stroke-transparent transition-[scale] transform-fill group-hover/mark:scale-140 group-focus-visible/mark:stroke-ink group-data-open/mark:scale-140 group-data-twin/mark:scale-140",
                        coloursOf(slots, ticker).fill,
                      )}
                    />
                  </ChartMark>
                );
              })}
            </g>
          ))}
        </svg>
        <Places places={places} />
      </div>
    </div>
  );
}
