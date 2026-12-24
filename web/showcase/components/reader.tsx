"use client"; // Its eyes follow the pointer.

import { useEffect, useRef } from "react";

import { gazeAt } from "../lib/gaze";

/** How many dots each row of the figure has, from the top. */
const ROWS = [7, 9, 11, 11, 11, 11, 11, 11];
const WIDEST = Math.max(...ROWS);

/** Each dot of the figure, a unit apart. The ones with nothing above them catch the light. */
const DOTS = ROWS.flatMap((count, row) =>
  Array.from({ length: count }, (_, at) => ({
    x: (WIDEST - count) / 2 + at + 0.5,
    y: row + 0.5,
    lit: Math.abs(at - (count - 1) / 2) > ((ROWS[row - 1] ?? 0) - 1) / 2,
  })),
);

/**
 * The reader: a small figure of dots, like the film behind it. It comes up behind the upper edge of the window when the
 * page opens, above the search, and its eyes follow the pointer. That is all it does. It takes no clicks, and a screen reader never meets
 * it. Without a script, or with less motion, it is there and looks at the table (app/hero.css).
 */
export function Reader() {
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let [frame, to] = [0, { x: 0, y: 0 }];

    const look = () => {
      frame = 0;
      const box = root.getBoundingClientRect();
      if (box.bottom < 0) return; // It is out of sight.
      const { x, y } = gazeAt({ x: box.left + box.width / 2, y: box.top + box.height / 2 }, to);
      root.style.setProperty("--look-x", x.toFixed(3));
      root.style.setProperty("--look-y", y.toFixed(3));
    };
    const onMove = ({ clientX, clientY }: PointerEvent) => {
      to = { x: clientX, y: clientY };
      frame ||= requestAnimationFrame(look);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div ref={rootRef} aria-hidden className="reader">
      <div className="reader-body">
        <svg viewBox={`0 0 ${WIDEST} ${ROWS.length}`}>
          {DOTS.map(({ x, y, lit }) => (
            <circle key={`${x} ${y}`} cx={x} cy={y} r={0.436} fill={lit ? "#c3cbff" : "#93a3ff"} />
          ))}
        </svg>
        <span className="reader-eyes" />
      </div>
    </div>
  );
}
