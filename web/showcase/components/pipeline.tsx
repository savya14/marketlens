import type { CSSProperties, ReactNode } from "react";

import { ValueCell } from "@/components/financials-table";
import { CheckIcon, Icon } from "@/components/icons";
import { ALONE, TextLink } from "@/components/text-link";
import { formatCount } from "@/lib/format";
import { cn } from "@/lib/utils";

import { TOTALS } from "../lib/measured";
import {
  curve,
  layoutOf,
  type Line,
  type Phase,
  type Row,
  seen,
  SIZE,
  type Step,
  undrawn,
} from "../lib/pipeline";
import { StepIcon } from "./pipeline-icons";
import { Unfold } from "./unfold";

/** Where the two lines leave the last card, above and below its middle, and where they end. */
const LEAVE = { shown: SIZE.line - 8, left: SIZE.line + 8 };
const ARRIVE = { shown: SIZE.shown + SIZE.into, left: SIZE.left + SIZE.into };

/**
 * The way of a number from the SEC to the page. On a large screen it is a stage that stands still while the
 * page scrolls, and its track moves sideways, one pixel for one pixel. On a phone, in a low window, without
 * JavaScript and for whoever wants less motion it is the same list from top to bottom. The elements are the
 * same in both; pipeline.css places them, and lib/follow.ts moves them.
 */
export function Pipeline({ phases }: { phases: Phase[] }) {
  const { lines, split, width } = layoutOf(phases.map(({ steps }) => steps.length));
  const sizes = Object.fromEntries(
    Object.entries({ ...SIZE, track: width }).map(([name, size]) => [`--p-${name}`, size]),
  );
  const numbers = new Map(phases.flatMap(({ steps }) => steps).map(({ id }, at) => [id, at + 1]));
  return (
    <section
      id="how"
      data-follows="pipeline"
      aria-labelledby="how-title"
      className="pipeline border-t border-line bg-band"
      style={sizes as CSSProperties}
    >
      <div data-part="stage" className="pipeline-stage">
        <div data-part="track" data-units={width} className="pipeline-track">
          <div className="pipeline-title">
            <h2 id="how-title" className="font-display">
              How a number gets here
            </h2>
            <TextLink href="/how-it-is-built" className={cn(ALONE, "pipeline-more")}>
              How it is built, and what was measured
            </TextLink>
          </div>
          <div data-part="list" className="pipeline-list">
            <div data-part="flow" className="pipeline-flow">
              <div aria-hidden data-part="rail" className="pipeline-rail" />
              <ol className="pipeline-phases">
              {phases.map(({ name, lead, steps }, at) => (
                <li key={name} className="pipeline-phase">
                  <div className="pipeline-head">
                    <h3 className="flex items-center gap-3 font-display text-heading">
                      <span className="inline-flex h-7 items-center gap-1.5 rounded-control bg-card pr-1 pl-2.5 font-sans text-tag font-semibold tracking-widest text-ink-2 uppercase shadow-card">
                        Phase
                        <span className="grid h-5 min-w-5 place-items-center rounded-[4px] bg-ink px-1 tracking-normal text-bg tabular-nums">
                          {at + 1}
                        </span>
                      </span>
                      {name}
                    </h3>
                    <p className="mt-1.5 pl-6 text-sm text-ink-2 sideways:pl-0">{lead}</p>
                  </div>
                  <ol className="pipeline-steps">
                    {steps.map((step) => (
                      <StepCard key={step.id} step={step} number={numbers.get(step.id) ?? 0} />
                    ))}
                  </ol>
                </li>
              ))}
              </ol>
            </div>
            <Ends split={split} />
            <div data-part="lines" aria-hidden className="pipeline-lines">
              <svg viewBox={`0 0 ${width} ${SIZE.frame}`} fill="none">
                <mask id="left-out" maskUnits="userSpaceOnUse" x="0" y="0" width={width} height={SIZE.frame}>
                  <path
                    d={curve(split, LEAVE.left, ARRIVE.left)}
                    pathLength="1"
                    stroke="white"
                    className="pipeline-drawn"
                    style={{ strokeDashoffset: undrawn(split) }}
                  />
                </mask>
                <g className="stroke-line">
                  {lines.map(({ from, to }) => (
                    <path key={from} d={`M${from} ${SIZE.line}H${to}`} />
                  ))}
                  <path d={curve(split, LEAVE.shown, ARRIVE.shown)} />
                  <path d={curve(split, LEAVE.left, ARRIVE.left)} strokeDasharray="7 6" />
                </g>
                <g className="stroke-film">
                  {lines.map((line) => (
                    <path
                      key={line.from}
                      d={`M${line.from} ${SIZE.line}H${line.to}`}
                      pathLength="1"
                      className="pipeline-drawn"
                      style={{ strokeDashoffset: undrawn(line) }}
                    />
                  ))}
                  <path
                    d={curve(split, LEAVE.shown, ARRIVE.shown)}
                    pathLength="1"
                    className="pipeline-drawn"
                    style={{ strokeDashoffset: undrawn(split) }}
                  />
                  <path
                    d={curve(split, LEAVE.left, ARRIVE.left)}
                    strokeDasharray="7 6"
                    mask="url(#left-out)"
                  />
                </g>
                <g className="fill-film">
                  {lines.flatMap(({ from, to }) =>
                    [from, to].map((x) => <circle key={x} cx={x} cy={SIZE.line} r="5.5" />),
                  )}
                  {[LEAVE.shown, LEAVE.left].map((y) => (
                    <circle key={y} cx={split.from} cy={y} r="5.5" />
                  ))}
                  {[ARRIVE.shown, ARRIVE.left].map((y) => (
                    <circle key={y} cx={split.to} cy={y} r="5.5" />
                  ))}
                </g>
              </svg>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function StepCard({ step, number }: { step: Step; number: number }) {
  const { id, name, question, about, rows, leftOut, rule } = step;
  return (
    <li className="pipeline-step">
      <span aria-hidden data-part="dot" className="pipeline-dot" />
      <div className="pipeline-card rounded-window bg-card p-3 pb-1 shadow-card">
        <h4 className="flex items-center gap-2.5 pb-3 text-base font-semibold">
          <Tile>
            <StepIcon of={id} />
          </Tile>
          {name}
          <span className="ml-auto grid h-7 min-w-7 place-items-center rounded-control bg-well px-1.5 text-micro font-normal text-ink-2">
            {number}
          </span>
        </h4>
        <div className="space-y-2.5">
          <Box>
            <p className="text-caption text-ink-2">We ask</p>
            <p className="text-sm">{question}</p>
          </Box>
          {rows.length > 0 && (
            <Box>
              {about && <p className="mb-1.5 text-caption text-ink-2">{about}</p>}
              <dl className="space-y-1.5">
                {rows.map((row) => (
                  <CardRow key={row.label} row={row} />
                ))}
              </dl>
            </Box>
          )}
          {leftOut && (
            <Box className="bg-well-deep">
              <p className="text-caption font-semibold text-note">Left out here</p>
              <p className="text-sm">{leftOut}</p>
            </Box>
          )}
        </div>
        <Unfold title="The rule" of={name}>
          <p>{rule}</p>
        </Unfold>
      </div>
    </li>
  );
}

function CardRow({ row }: { row: Row }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-sm text-ink-2">{row.label}</dt>
      <dd className="text-right text-caption wrap-anywhere">
        {"text" in row ? (
          row.text
        ) : (
          <span className={cn("font-medium", hasMarks(row) && "mr-3")}>
            <ValueCell {...row.subject} />
          </span>
        )}
      </dd>
    </div>
  );
}

/** Room for the letter that hangs beside a derived, restated or counted value. */
const hasMarks = (row: Row) =>
  "subject" in row &&
  (row.subject.value.derivation !== "reported" ||
    row.subject.value.restated ||
    row.subject.value.count_date !== null);

/** What becomes of a number: it is shown, or a dash is. */
function Ends({ split }: { split: Line }) {
  return (
    <div data-part="ends" className="pipeline-ends">
      {/* The same two curves for the list, where they go down: grey, and filled from above. */}
      {["pipeline-fork", "pipeline-fork pipeline-fork-lit"].map((name) => (
        <svg key={name} aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className={name}>
          <path d="M0 0C0 60 23 40 23 100" vectorEffect="non-scaling-stroke" />
          <path
            d="M0 0C0 60 75.5 40 75.5 100"
            vectorEffect="non-scaling-stroke"
            strokeDasharray="7 6"
          />
        </svg>
      ))}
      <End
        top={SIZE.shown}
        label={{ text: "It adds up", middle: (LEAVE.shown + ARRIVE.shown) / 2 }}
        split={split}
        icon={
          <Tile className="bg-film text-on-film">
            <CheckIcon />
          </Tile>
        }
        name="Shown, with its receipt"
        count={formatCount(TOTALS.values)}
      >
        Every one is a link to its filing, and its receipt says what we did to it.
      </End>
      <End
        top={SIZE.left}
        label={{ text: "It does not", middle: (LEAVE.left + ARRIVE.left) / 2 }}
        split={split}
        icon={
          <Tile className="border border-dashed border-control bg-transparent">
            <Icon>
              <path d="M3 8h10" />
            </Icon>
          </Tile>
        }
        name="Left out, shown as a dash"
        count={formatCount(TOTALS.leftOut)}
      >
        A value that is missing or does not fit is never guessed, and never a zero.
      </End>
    </div>
  );
}

function End({
  top,
  label,
  split,
  icon,
  name,
  count,
  children,
}: {
  /** Where it stands on the stage, and what the line to it says in its middle, at this height. */
  top: number;
  label: { text: string; middle: number };
  split: Line;
  icon: ReactNode;
  name: string;
  count: string;
  children: ReactNode;
}) {
  const place = {
    "--top": top,
    "--label": label.middle - top,
    "--seen": seen((split.from + split.to) / 2 - 40),
  };
  return (
    <div
      className="pipeline-end rounded-window bg-card p-3 shadow-card"
      style={place as CSSProperties}
    >
      <p className="pipeline-label text-caption font-medium">{label.text}</p>
      <h3 className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 pb-3 text-base font-semibold">
        {icon}
        {name}
        <span className="rounded-full border border-line px-2 py-0.5 text-micro font-medium tabular-nums text-ink-2 sm:ml-auto">
          {count}
        </span>
      </h3>
      <Box>
        <p className="text-sm text-ink-2">{children}</p>
      </Box>
    </div>
  );
}

function Tile({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn("grid size-7 shrink-0 place-items-center rounded-control bg-well", className)}
    >
      {children}
    </span>
  );
}

function Box({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-panel bg-well px-3 py-2.5", className)}>{children}</div>;
}
