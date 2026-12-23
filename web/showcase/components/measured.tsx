import type { ReactNode } from "react";

import { SecLink } from "@/components/text-link";
import { formatCount, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

import { cellsPath, rowsOf } from "../lib/cells";
import { COVERAGE, FIGURES, MEASURED_ON, REPORTS, SPEED } from "../lib/measured";
import { Section } from "./section";

/** What was measured, each number with a drawing that is made of it. */
export function Measured() {
  const reports = REPORTS.parts.reduce((sum, { count }) => sum + count, 0);
  return (
    <Section
      id="measured"
      title="Measured, not promised"
      lead={`On the full app with 50 companies, on ${formatDate(MEASURED_ON)}. Each drawing is made of its number.`}
      className="bg-band"
    >
      <div className="mt-14 grid gap-x-12 md:grid-cols-2 lg:mt-20 lg:grid-cols-12">
        <Fact fact={REPORTS} wide>
          {[59, 118].map((columns) => (
            <Cells
              key={columns}
              id={`reports-${columns}`}
              columns={columns}
              rows={rowsOf(reports, columns)}
              label={`${REPORTS.number} cells: ${REPORTS.parts.map(({ count, name }) => `${formatCount(count)} ${name}`).join(" and ")}`}
              className={cn("w-full", columns === 59 ? "sm:hidden" : "max-sm:hidden")}
            >
              {REPORTS.parts.map(({ count }, at) => {
                const from = REPORTS.parts.slice(0, at).reduce((sum, part) => sum + part.count, 0);
                return (
                  <path
                    key={from}
                    d={cellsPath(from, from + count, columns)}
                    fill={`url(#reports-${columns})`}
                    opacity={at === 0 ? 1 : 0.42}
                  />
                );
              })}
            </Cells>
          ))}
          <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-caption text-ink-2">
            {REPORTS.parts.map(({ count, name }, at) => (
              <span key={name} className="flex items-center gap-2">
                <span className={cn("size-2 rounded-[1px] bg-film", at > 0 && "opacity-42")} />
                {formatCount(count)} {name}
              </span>
            ))}
          </p>
        </Fact>
        {COVERAGE.map((fact) => (
          <Fact key={fact.number} fact={fact} className="lg:col-span-4">
            <Cells
              id={`share-${fact.percent}`}
              columns={20}
              rows={5}
              label={`A field of 100 cells with ${100 - fact.percent} left open`}
              className="w-full"
            >
              <path d={cellsPath(0, fact.percent, 20)} fill={`url(#share-${fact.percent})`} />
              {Array.from({ length: 100 - fact.percent }, (_, at) => (
                <rect
                  key={at}
                  x={((fact.percent + at) % 20) + 0.06}
                  y={Math.floor((fact.percent + at) / 20) + 0.06}
                  width={0.68}
                  height={0.68}
                  className="fill-none stroke-note"
                  strokeWidth={0.12}
                />
              ))}
            </Cells>
          </Fact>
        ))}
        <Fact fact={FIGURES} className="md:col-span-2 lg:col-span-4">
          <Bulk {...FIGURES} />
        </Fact>
        <Fact fact={SPEED} wide>
          <Scale value={SPEED.milliseconds} target={SPEED.target} />
        </Fact>
      </div>
    </Section>
  );
}

/** The number, what it is and how it was found out. Beside its drawing when it is wide, else above it. */
function Fact({
  fact: { number, what, how, evidence },
  wide = false,
  className,
  children,
}: {
  fact: { number: string; what: string; how: string; evidence: { text: string; href: string } };
  wide?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      className={cn(
        "border-t border-line pt-6 pb-12",
        wide
          ? "grid grid-cols-1 gap-x-12 gap-y-7 md:col-span-2 lg:col-span-12 lg:grid-cols-subgrid"
          : "flex flex-col gap-y-7",
        className,
      )}
    >
      <div className={cn(wide && "lg:col-span-4")}>
        <h3>
          <span className="block text-title font-semibold">{number}</span>{" "}
          <span className="mt-1 block text-base font-normal text-balance">{what}</span>
        </h3>
        <p className="mt-2 text-caption text-ink-2">
          {how}{" "}
          <SecLink href={evidence.href} className="whitespace-nowrap">
            {evidence.text}
          </SecLink>
        </p>
      </div>
      {/* Beside each other, the drawings stand on one line. */}
      <div className={cn(wide ? "self-end lg:col-span-8" : "mt-auto")}>{children}</div>
    </div>
  );
}

/** A field of square cells. Its children are painted with the pattern `id`. */
function Cells({
  id,
  columns,
  rows,
  label,
  className,
  children,
}: {
  id: string;
  columns: number;
  rows: number;
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <svg
      role="img"
      aria-label={label}
      // Without the gap after the last column and row.
      viewBox={`0 0 ${columns - 0.2} ${rows - 0.2}`}
      className={cn("block text-film", className)}
    >
      <defs>
        <pattern id={id} width="1" height="1" patternUnits="userSpaceOnUse">
          <rect width="0.8" height="0.8" fill="currentColor" />
        </pattern>
      </defs>
      {children}
    </svg>
  );
}

/** So many that a cell stands for many; the last one is filled as far as there are some. */
function Bulk({ count, each, number }: { count: number; each: number; number: string }) {
  const columns = 54;
  const full = Math.floor(count / each);
  const [x, y] = [full % columns, Math.floor(full / columns)];
  return (
    <Cells
      id="figures"
      columns={columns}
      rows={rowsOf(count / each, columns)}
      label={`${number} figures, one cell for each ${formatCount(each)}`}
      className="w-full"
    >
      <path d={cellsPath(0, full, columns)} fill="url(#figures)" />
      <rect x={x} y={y} width={(0.8 * (count % each)) / each} height={0.8} fill="currentColor" />
    </Cells>
  );
}

/** Where the measured time lies on the way to the target. */
function Scale({ value, target }: { value: number; target: number }) {
  const steps = [0, 50, 100, 150, 200].filter((step) => step <= target);
  return (
    <div role="img" aria-label={`${value} milliseconds on a scale to the target of ${target}`}>
      <div className="relative h-10">
        <span
          className="absolute bottom-0 left-0 h-6 rounded-r-[4px] bg-film"
          style={{ width: `${(value / target) * 100}%` }}
        />
        <span
          className="absolute bottom-1 pl-2 text-sm font-semibold whitespace-nowrap tabular-nums"
          style={{ left: `${(value / target) * 100}%` }}
        >
          {value} ms
        </span>
        <span className="absolute inset-y-0 right-0 border-r-2 border-dashed border-control pr-2 text-caption text-ink-2">
          the target
        </span>
      </div>
      <div className="relative h-6 border-t border-control text-micro text-ink-3 tabular-nums">
        {steps.map((step) => (
          <span
            key={step}
            className="absolute top-0 -translate-x-1/2 pt-1.5 whitespace-nowrap first:translate-x-0 last:-translate-x-full"
            style={{ left: `${(step / target) * 100}%` }}
          >
            {step} ms
          </span>
        ))}
      </div>
    </div>
  );
}
