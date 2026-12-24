"use client"; // Its eyes follow the pointer.

import { useEffect, useRef } from "react";

import { gazeAt } from "../lib/gaze";

/**
 * The reader: a small figure of the same frosted glass as the window. It comes up behind the upper edge when the page
 * opens, and its eyes follow the pointer. That is all it does. It takes no clicks, and a screen reader never meets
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
        <span className="reader-eyes" />
      </div>
    </div>
  );
}
