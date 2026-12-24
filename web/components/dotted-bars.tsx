import type { CSSProperties } from "react";

import { ChartMark } from "@/components/period-chart";
import type { Schemas } from "@/lib/api/client";
import { depthOf, roundScale } from "@/lib/chart";
import { barPath, PERIOD } from "@/lib/dither";
import { formatTick } from "@/lib/format";

type Bar = { ticker: string; name: string; value: Schemas["MetricValue"] };

/** The plot and its squares, in pixels: whole squares, so that every edge is sharp. */
const HEIGHT = 222;
const SQUARE = 2;

/**
 * One metric of several companies as bars of small squares (app/globals.css, `dotted`). Every bar is a link to the
 * filing of its value, with a receipt, as in the other charts. They come up out of the line one after the other;
 * their names and the axis are there from the start.
 */
export function DottedBars({ label, bars, reports }: { label: string; bars: Bar[]; reports?: ReadonlySet<string> }) {
  const scale = roundScale(bars.map(({ value }) => value));
  const unit = bars[0]?.value.unit ?? "";
  return (
    <div className="pl-12">
      <div
        role="group"
        aria-label={`${label} of ${bars.map(({ name }) => name).join(", ")}`}
        data-marks=""
        className="dotted-bars relative"
        style={{ height: HEIGHT, "--bars": bars.length } as CSSProperties}
      >
        <svg aria-hidden width="0" height="0" className="absolute">
          <linearGradient id="dots-fade" x1="0" y1="1" x2="0" y2="0">
            <stop offset="0.15" stopColor="var(--lit)" />
            <stop offset="1" stopColor="var(--lit)" stopOpacity="0.35" />
          </linearGradient>
        </svg>
        {scale.ticks.map((tick) => (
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
        {bars.map(({ ticker, name, value }, at) => {
          const share = 1 - depthOf(Number(value.value), scale) / 100;
          const rows = Math.max(2, Math.round((share * HEIGHT) / SQUARE));
          return (
            <ChartMark key={ticker} label={label} value={value} company={name} reports={reports} reachable={at === 0}>
              <span className="flex h-full items-end justify-center overflow-clip">
                <svg
                  data-spot=""
                  aria-hidden
                  height={rows * SQUARE}
                  className="dotted-bar block w-8 sm:w-12"
                  style={{ "--at": at } as CSSProperties}
                >
                  <pattern
                    id={`dots-${ticker}`}
                    width={PERIOD * SQUARE}
                    height={rows * SQUARE}
                    patternUnits="userSpaceOnUse"
                  >
                    <path d={barPath(rows)} transform={`scale(${SQUARE})`} stroke="url(#dots-fade)" className="dotted-dots" />
                  </pattern>
                  <rect width="100%" height="100%" className="dotted-ground" />
                  <rect width="100%" height="100%" fill={`url(#dots-${ticker})`} />
                  <rect width="100%" height="4" className="dotted-edge" />
                  <rect width="100%" height="2" className="dotted-edge" />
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
