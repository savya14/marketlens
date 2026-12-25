import { RingCanvas } from "@/components/dotted-canvas";
import { LIFTED, PALEST, ringPaths, UNSET } from "@/lib/dither";
import { SQUARE } from "@/lib/dots";
import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";

type Part = {
  name: string;
  /** One word for it, for the label beside the pointer. */
  short: string;
  count: number;
};

/** In squares. */
const RADIUS = 53;
const HOLE = 31;
const SIZE = RADIUS * 2;
/** Around it is room for a part that comes out. */
const ROOM = SIZE + LIFTED * 2;

/** What something is made of, as a ring of small squares; the numbers are below it. The first part is the darkest. */
export function DottedRing({ parts, unit }: { parts: [Part, Part]; unit: string }) {
  const counts = parts.map(({ count }) => count);
  const total = counts.reduce((sum, count) => sum + count, 0);
  const slices = ringPaths(counts, SIZE, HOLE);
  return (
    <div className="flex flex-1 flex-col">
      <div className="grid flex-1 place-items-center py-6">
        <div
          data-dots=""
          className="relative grid place-items-center"
          style={{ width: ROOM * SQUARE, height: ROOM * SQUARE }}
        >
          <svg
            aria-hidden
            width={SIZE * SQUARE}
            height={SIZE * SQUARE}
            viewBox={`0 0 ${SIZE} ${SIZE}`}
            className="dotted-still"
          >
            {slices.map(({ all, dots }, at) => {
              const colour = at > 0 ? "var(--dots-pale)" : "var(--dots)";
              return (
                <g key={parts[at]?.name}>
                  <radialGradient
                    id={`ring-fade-${at}`}
                    gradientUnits="userSpaceOnUse"
                    cx={RADIUS}
                    cy={RADIUS}
                    r={RADIUS}
                  >
                    <stop offset={HOLE / RADIUS} stopColor={colour} stopOpacity={PALEST} />
                    <stop offset="1" stopColor={colour} />
                  </radialGradient>
                  <path d={all} stroke={`url(#ring-fade-${at})`} opacity={UNSET} className="dotted-dots" />
                  <path d={dots} stroke={`url(#ring-fade-${at})`} className="dotted-dots" />
                </g>
              );
            })}
          </svg>
          <p className="absolute text-center">
            <span className="block font-display text-title leading-none">{formatCount(total)}</span>
            <span className="mt-1 block text-micro/4.5 text-ink-2">{unit}</span>
          </p>
          <RingCanvas
            shares={counts}
            radius={RADIUS}
            hole={HOLE}
            title={unit}
            parts={parts.map(({ short, count }) => ({ name: short, text: formatCount(count) }))}
          />
        </div>
      </div>
      <ul className="space-y-1.5 text-caption">
        {parts.map(({ name, count }, at) => (
          <li key={name} className="flex items-center gap-2">
            <span aria-hidden className={cn("size-2.5 rounded-[3px]", at > 0 ? "bg-(--dots-pale)" : "bg-(--dots)")} />
            {name}
            <span className="ml-auto text-ink-2 tabular-nums">
              {formatCount(count)} · {Math.round((count / total) * 100)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
