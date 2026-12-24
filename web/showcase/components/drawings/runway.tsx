"use client"; // The mark goes where the pointer is.

import { type PointerEvent, useEffect, useRef, useState } from "react";

import { wantsStillness } from "@/lib/motion";

import { area, line, onPlane, type Point, project, silhouette } from "../../lib/iso";
import { meant, pagesAt, type Stop } from "../../lib/runway";
import { Drawing, Place, Slide, Solid } from "./drawing";

const [LENGTH, WIDE, HIGH, TILE] = [280, 46, 6, 34];
const MIDDLE = WIDE / 2;
/** The callout, and how high it is over the mark. */
const [BOX_WIDE, BOX_HIGH, RISES] = [118, 46, 66];
/** How long the mark needs for most of the way to the pointer, in milliseconds. */
const LAG = 70;

const steps = (count: number) => Array.from({ length: count }, (_, at) => at);

/** A time that goes to `wanted` smoothly, from wherever it is. */
function useGliding(wanted: number): number {
  const [shown, setShown] = useState(wanted);
  const shownRef = useRef(wanted);
  useEffect(() => {
    let last: number | undefined;
    let frame = requestAnimationFrame(function step(now) {
      const passed = Math.min(now - (last ?? now - 16), 64);
      last = now;
      const left = wanted - shownRef.current;
      const there = Math.abs(left) < 0.3 || wantsStillness();
      shownRef.current = there ? wanted : shownRef.current + left * (1 - Math.exp(-passed / LAG));
      setShown(shownRef.current);
      if (!there) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [wanted]);
  return shown;
}

/**
 * The way to the target, to scale, and how little of it was needed. Our mark runs from the start to the time that was
 * measured. Then it follows a pointer or a finger along the track, and the callout says how many pages had answered by
 * then; let go, it returns. A slider that only the keyboard and a screen reader find does the same.
 */
export function RunwayDrawing({ value, target, stops }: { value: number; target: number; stops: readonly Stop[] }) {
  const [wanted, setWanted] = useState(value);
  const [held, setHeld] = useState(false);
  const drawingRef = useRef<SVGGElement>(null);
  const time = useGliding(wanted);

  // It goes uphill to the right: from the front, where y is large, to the back.
  const at = (when: number) => LENGTH - (when / target) * LENGTH;
  const across = (when: number, from: number, to: number) => line([from, at(when)], [to, at(when)]);

  function follow({ clientX, clientY }: PointerEvent<SVGGElement>) {
    const screen = drawingRef.current?.getScreenCTM();
    if (!screen) return;
    // Only from left to right: then a pointer on the mark means the time at which the mark stands.
    const { x } = new DOMPoint(clientX, clientY).matrixTransform(screen.inverse());
    const [first] = project([MIDDLE, at(0)]);
    const [last] = project([MIDDLE, at(target)]);
    setWanted(meant(((x - first) / (last - first)) * target, stops, target));
    setHeld(true);
  }
  function letGo() {
    setWanted(value);
    setHeld(false);
  }
  // A finger has no place where it rests: the mark stays until something else is touched.
  useEffect(() => {
    if (!held) return;
    const away = ({ target: touched }: globalThis.PointerEvent) => {
      if (touched instanceof Node && !drawingRef.current?.contains(touched)) letGo();
    };
    window.addEventListener("pointerdown", away);
    return () => window.removeEventListener("pointerdown", away);
  });

  const start: Point = [0, at(0) - at(value)];
  const run = { from: start, after: 250, time: 900 };
  const [markX, markY] = project([MIDDLE, at(time), TILE + 6]);
  // At the start it stands above the mark to its right. On the way it goes over to the left side, and at the target it is
  // beside the mark, so it never leaves the card and never covers the mark.
  const part = time / target;
  const box = { x: markX + 26 - part * (BOX_WIDE + 60), y: markY - RISES + 44 * part ** 6 };
  const label = Math.round(time);
  return (
    <>
      <input
        type="range"
        min={0}
        max={target}
        value={wanted}
        onChange={({ currentTarget }) => setWanted(Number(currentTarget.value))}
        onBlur={letGo}
        aria-label="Milliseconds after a page was asked for"
        aria-valuetext={`${wanted} ms: ${pagesAt(wanted, stops, target)}`}
        className="runway-time sr-only noscript:hidden"
      />
      <Drawing size={[352, 246]} origin={[250, 52]} hint="Move along the track">
        <g
          ref={drawingRef}
          className="runway"
          onPointerMove={follow}
          onPointerDown={follow}
          onPointerLeave={({ pointerType }) => pointerType === "mouse" && letGo()}
        >
          <path className="hit" d={silhouette({ x: -24, y: -14, z: -HIGH, w: WIDE + 62, d: LENGTH + 28, h: HIGH + TILE })} />
          <Solid block={{ z: -HIGH, w: WIDE, d: LENGTH, h: HIGH }} />
          {/* What was needed. */}
          <Slide {...run} within={{ w: WIDE, d: LENGTH, h: 0 }}>
            <path
              d={area([0, LENGTH], [0, at(time)], [WIDE, at(time)], [WIDE, LENGTH])}
              className="fill-film-soft stroke-film-fill"
            />
          </Slide>
          <path
            d={steps(target / 10 + 1)
              .map((ten) => across(ten * 10, WIDE, WIDE - (ten % 5 === 0 ? 10 : 5)))
              .join("")}
            className="stroke-control"
          />
          {/* The other times that were measured. */}
          <path
            d={stops.filter(([stop]) => stop !== value).map(([stop]) => across(stop, 0, WIDE)).join("")}
            strokeDasharray="2 3"
            className="stroke-film-fill"
          />
          <path
            d={line([MIDDLE, at(Math.min(time + 12, target - 6))], [MIDDLE, at(target - 6)])}
            strokeDasharray="6 6"
            className="march stroke-control"
          />
          {/* The target: a line across. */}
          <path d={area([0, at(target)], [WIDE, at(target)], [WIDE, at(target - 5)], [0, at(target - 5)])} className="fill-draw" />
          {steps(target / 50 + 1).map((step) => (
            <text key={step} transform={onPlane("uphill", [WIDE + 13, at(step * 50) + (step ? 12 : 4)])} y="10">
              {step * 50}
            </text>
          ))}
          <Place after={900} drop={0}>
            <path
              d={`M${markX} ${markY - 4}V${box.y + BOX_HIGH / 2}H${box.x + BOX_WIDE / 2}`}
              strokeDasharray="3 3"
              className="march stroke-film-fill"
            />
          </Place>
          {/* Our mark stands where the time ends. */}
          <Slide {...run}>
            <path d={line([MIDDLE, at(time)], [MIDDLE, at(time), 6])} className="stroke-film-fill" />
            <g transform={onPlane("right", [MIDDLE, at(time) + TILE / 2, TILE + 6])}>
              <rect width={TILE} height={TILE} rx={TILE * 0.25} className="fill-film-fill stroke-none" />
              <path
                d={`M0 ${TILE * 0.28}h${TILE * 0.62}M${TILE * 0.38} ${TILE * 0.72}h${TILE * 0.62}`}
                className="stroke-on-film-deep/50"
                strokeWidth="2"
                strokeLinecap="butt"
              />
              <path
                d={`M${TILE * 0.19} ${TILE * 0.5}h${TILE * 0.62}`}
                className="stroke-on-film-deep"
                strokeWidth="4"
                strokeLinecap="butt"
              />
            </g>
          </Slide>
          <Place after={900} drop={0}>
            <g transform={`translate(${box.x} ${box.y})`}>
              <rect width={BOX_WIDE} height={BOX_HIGH} rx="6" strokeDasharray="3 3" className="march fill-card stroke-film-fill" />
              <text x={BOX_WIDE / 2} y="20" textAnchor="middle" className="strong large">
                {label} ms
              </text>
              <text x={BOX_WIDE / 2} y="37" textAnchor="middle">
                {pagesAt(label, stops, target)}
              </text>
            </g>
          </Place>
        </g>
      </Drawing>
    </>
  );
}
