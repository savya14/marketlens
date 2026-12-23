import { ChartMark, GridLines, Places } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { depthOf, middleOf, roundScale, shares, spread, stretches } from "@/lib/chart";
import type { Slots } from "@/lib/compare";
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

/** Room for a line of text, in percent of the lowest plot (16rem, on a phone). */
const LABEL_GAP = 7;

/**
 * One metric of several companies, as a line for each. A line is named at its end and not in a legend.
 * Points are links with receipts, like everywhere; the column of a period is divided between them, so
 * the pointer finds the nearest one.
 */
export function ComparisonChart({
  comparison: { label, series, unit },
  slots,
  reports,
}: {
  comparison: Schemas["Comparison"];
  slots: Slots;
  reports?: ReadonlySet<string>;
}) {
  const places = timeline(columnsOf(series.map(({ values }) => values)));
  const scale = roundScale(series.flatMap(({ values }) => values));
  const lines = series
    .map(({ ticker, name, values }) => {
      const shown = places.map((place) => valueAt(values, place));
      const depths = shown.map((value) => value && depthOf(Number(value.value), scale));
      return { ticker, name, shown, depths, last: depths.findLastIndex((depth) => depth !== undefined) };
    })
    .filter(({ last }) => last !== -1);
  const areas = places.map((_, at) => shares(lines.map(({ depths }) => depths[at])));
  const labels = spread(
    lines.map(({ depths, last }) => depths[last] ?? 0),
    LABEL_GAP,
  );
  const x = (at: number) => `${middleOf(at, places.length)}%`;
  const end = x(places.length - 1);

  return (
    <div className="@container/plot">
      <div className="@container/chart pr-10 pl-12 @xl/plot:pr-4 @xl/plot:pl-14">
        <svg
          role="group"
          aria-label={`${label} of ${lines.map(({ ticker }) => ticker).join(", ")} as a chart, ${places[0]?.label} to ${places.at(-1)?.label}`}
          className="block h-64 w-full overflow-visible @xl/plot:h-80"
        >
          <GridLines scale={scale} unit={unit} />
          <line
            x2="100%"
            y1={`${depthOf(0, scale)}%`}
            y2={`${depthOf(0, scale)}%`}
            className="stroke-control"
            shapeRendering="crispEdges"
          />
          {lines.map(({ ticker, shown, depths, last }, at) => {
            const colours = coloursOf(slots, ticker);
            const from = `${depths[last]}%`;
            const to = `${labels[at]}%`;
            return (
              <g key={ticker} aria-hidden>
                {stretches(shown).map(([start, stop]) => (
                  <line
                    key={start}
                    x1={x(start)}
                    y1={`${depths[start]}%`}
                    x2={x(stop)}
                    y2={`${depths[stop]}%`}
                    strokeWidth={2}
                    className={colours.stroke}
                  />
                ))}
                {last < places.length - 1 && (
                  // This company's newest year is an older one: a thin way from there to its name.
                  <line
                    x1={x(last)}
                    y1={from}
                    x2={end}
                    y2={from}
                    strokeDasharray="2 4"
                    className={colours.stroke}
                  />
                )}
                {/* A nested picture, so that its sides are in pixels while its height is the plot's. */}
                <svg x={end} width={1} height="100%" className="overflow-visible">
                  <line x1={7} y1={from} x2={14} y2={to} className={colours.stroke} />
                  {/* With an edge in the colour of the page: a line behind it does not strike it through. */}
                  <text
                    x={18}
                    y={to}
                    dominantBaseline="central"
                    strokeWidth={5}
                    className="fill-ink stroke-bg text-micro font-medium [paint-order:stroke]"
                  >
                    {ticker}
                  </text>
                </svg>
              </g>
            );
          })}
          {lines.map(({ ticker, name, shown, depths }, line) => (
            <g key={ticker} data-line={ticker}>
              {shown.map((value, at) => {
                if (value === undefined) return null;
                const area = areas[at]?.[line];
                const newest = line === 0 && !shown.slice(at + 1).some(Boolean);
                return (
                  <ChartMark
                    key={places[at]?.key}
                    label={label}
                    value={value}
                    company={name ?? ticker}
                    reports={reports}
                    reachable={newest}
                  >
                    <rect
                      x={`${(100 / places.length) * at}%`}
                      y={`${area?.top}%`}
                      width={`${100 / places.length}%`}
                      height={`${area?.height}%`}
                      className="fill-film/0"
                    />
                    <circle
                      data-spot=""
                      cx={x(at)}
                      cy={`${depths[at]}%`}
                      r={5}
                      strokeWidth={2}
                      className={cn(
                        "origin-center stroke-bg transition-transform transform-fill group-hover/mark:scale-140 group-focus-visible/mark:stroke-ink group-data-open/mark:scale-140 group-data-twin/mark:scale-140",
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
