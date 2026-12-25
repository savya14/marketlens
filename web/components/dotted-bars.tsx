import type { CSSProperties } from "react";

import { BarsCanvas } from "@/components/dotted-canvas";
import { ChartMark } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { depthOf, roundScale } from "@/lib/chart";
import { barPath, PALEST, PERIOD, UNSET } from "@/lib/dither";
import { SQUARE } from "@/lib/dots";
import { formatTick } from "@/lib/format";

type Bar = { ticker: string; name: string; value: Schemas["MetricValue"] };

/** The plot, in pixels: whole squares, so that every edge is sharp. */
const HEIGHT = 222;

/**
 * One metric of several companies as bars of small squares. Every bar is a link to the filing of its value, with a
 * receipt, as in the other charts. They rise one after the other (components/dotted-canvas.tsx); their names and the
 * axis are there from the start, and without JavaScript the bars are too.
 */
export function DottedBars({ label, bars, reports }: { label: string; bars: Bar[]; reports?: ReadonlySet<string> }) {
  const values = bars.map(({ value }) => value);
  const round = roundScale(values);
  // The highest bar goes to the top of the plot, so the last line is the last round number below it.
  const scale = { low: 0, high: Math.max(...values.map(({ value }) => Number(value))) };
  const unit = values[0]?.unit ?? "";
  const shares = values.map(({ value }) => Math.max(0, 1 - depthOf(Number(value), scale) / 100));
  return (
    <div className="pl-12">
      <div
        role="group"
        aria-label={`${label} of ${bars.map(({ name }) => name).join(", ")}`}
        data-marks=""
        data-dots=""
        data-title={label}
        className="dotted-bars relative"
        style={{ height: HEIGHT, "--bars": bars.length } as CSSProperties}
      >
        <svg aria-hidden width="0" height="0" className="absolute">
          <linearGradient id="dots-fade" x1="0" y1="1" x2="0" y2="0">
            <stop stopColor="var(--dots)" />
            <stop offset="1" stopColor="var(--dots)" stopOpacity={PALEST} />
          </linearGradient>
        </svg>
        {round.ticks
          .filter((tick) => tick >= 0 && tick <= scale.high)
          .map((tick) => (
            <span
              key={tick}
              aria-hidden
              className="absolute inset-x-0 border-t border-dashed border-line"
              style={{ top: `${depthOf(tick, scale)}%` }}
            >
              <span className="absolute right-full mr-2.5 -translate-y-1/2 font-mono text-axis text-ink-3">
                {formatTick(tick, unit)}
              </span>
            </span>
          ))}
        <BarsCanvas shares={shares} />
        {bars.map(({ ticker, name, value }, at) => {
          const rows = Math.max(2, Math.round((shares[at]! * HEIGHT) / SQUARE));
          return (
            <ChartMark key={ticker} label={label} value={value} company={name} reports={reports} reachable={at === 0}>
              <span className="relative flex h-full items-end justify-center">
                <svg data-spot="" aria-hidden height={rows * SQUARE} className="dotted-still block w-3/5">
                  <pattern
                    id={`dots-${ticker}`}
                    width={PERIOD * SQUARE}
                    height={rows * SQUARE}
                    patternUnits="userSpaceOnUse"
                  >
                    <path d={barPath(rows)} transform={`scale(${SQUARE})`} stroke="url(#dots-fade)" className="dotted-dots" />
                  </pattern>
                  <rect width="100%" height="100%" fill="url(#dots-fade)" opacity={UNSET} />
                  <rect width="100%" height="100%" fill={`url(#dots-${ticker})`} />
                  <rect width="100%" height="2" className="fill-(--dots)" opacity="0.7" />
                  <rect width="100%" height="4" className="fill-(--dots)" opacity="0.35" />
                </svg>
              </span>
            </ChartMark>
          );
        })}
      </div>
      <div aria-hidden className="mt-2 grid auto-cols-fr grid-flow-col text-center font-mono text-axis text-ink-3">
        {bars.map(({ ticker }) => (
          <span key={ticker}>{ticker}</span>
        ))}
      </div>
    </div>
  );
}
