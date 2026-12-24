import { ringPaths } from "@/lib/dither";
import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";

type Part = { name: string; count: number };

/** In squares of 2 pixels. */
const SIZE = 106;
const HOLE = 32;

/** What something is made of, as a ring of small squares; the numbers are below it. The first part is the darkest. */
export function DottedRing({ parts, unit }: { parts: [Part, Part]; unit: string }) {
  const total = parts.reduce((sum, { count }) => sum + count, 0);
  const slices = ringPaths(parts.map(({ count }) => count), SIZE, HOLE);
  return (
    <div className="dotted-ring flex flex-1 flex-col">
      <div className="relative grid flex-1 place-items-center py-6">
        <svg aria-hidden width={SIZE * 2} height={SIZE * 2} viewBox={`0 0 ${SIZE} ${SIZE}`} className="dotted-sweep">
          {slices.map(({ all, dots }, at) => (
            <g key={parts[at]?.name} className={cn("dotted-part", at > 0 && "dotted-pale")}>
              <radialGradient
                id={`ring-fade-${at}`}
                gradientUnits="userSpaceOnUse"
                cx={SIZE / 2}
                cy={SIZE / 2}
                r={SIZE / 2}
              >
                <stop offset={HOLE / (SIZE / 2)} stopColor="var(--lit)" stopOpacity="0.35" />
                <stop offset="0.92" stopColor="var(--lit)" />
              </radialGradient>
              <path d={all} className="dotted-ground" />
              <path d={dots} stroke={`url(#ring-fade-${at})`} className="dotted-dots" />
            </g>
          ))}
        </svg>
        <p className="absolute text-center">
          <span className="block font-display text-title leading-none">{formatCount(total)}</span>
          <span className="mt-1 block text-micro/4.5 text-ink-2">{unit}</span>
        </p>
      </div>
      <ul className="space-y-1.5 text-caption">
        {parts.map(({ name, count }, at) => (
          <li key={name} className="flex items-center gap-2">
            <span aria-hidden className={cn("dotted-key size-2.5 rounded-[3px]", at > 0 && "dotted-pale")} />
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
