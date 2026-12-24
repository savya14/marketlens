"use client"; // Its eyes follow the pointer.

import { useEffect, useRef } from "react";

import { gazeAt } from "../lib/gaze";

/** The least time between two blinks, in milliseconds. */
const REST = 3200;

/**
 * The reader: the mark of MarketLens with eyes and a magnifying glass. It pulls itself up behind the window of the
 * first screen, sends the lens to a number, and looks at whatever the visitor points at, taps or reaches with the
 * keyboard. A click makes it duck. It is only an ornament: nothing depends on it, and a screen reader never meets it.
 * Without a script, or with less motion, it stands there and looks at the number (app/hero.css).
 */
export function Reader() {
  const rootRef = useRef<HTMLDivElement>(null);
  const duckRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const stop = new AbortController();
    const listening = { passive: true, signal: stop.signal };
    let [frame, blinked, to] = [0, 0, { x: 0, y: 0 }];

    const look = () => {
      frame = 0;
      const box = root.getBoundingClientRect();
      if (box.bottom < 0) return; // It is out of sight.
      const { x, y } = gazeAt({ x: box.left + box.width / 2, y: box.top + box.height / 2 }, to);
      root.style.setProperty("--look-x", x.toFixed(3));
      root.style.setProperty("--look-y", y.toFixed(3));
      if (performance.now() - blinked < REST) return;
      blinked = performance.now();
      for (const lid of root.querySelectorAll("[data-eye]")) {
        lid.animate([{ scale: "1 1" }, { scale: "1 0.08" }, { scale: "1 1" }], { duration: 170 });
      }
    };
    const lookTo = (x: number, y: number) => {
      to = { x, y };
      frame ||= requestAnimationFrame(look);
    };
    const onPointer = ({ clientX, clientY }: PointerEvent) => lookTo(clientX, clientY);
    window.addEventListener("pointermove", onPointer, listening);
    window.addEventListener("pointerdown", onPointer, listening);
    document.addEventListener(
      "focusin",
      ({ target }) => {
        if (!(target instanceof Element)) return;
        const { left, top, width, height } = target.getBoundingClientRect();
        lookTo(left + width / 2, top + height / 2);
      },
      listening,
    );
    return () => {
      stop.abort();
      cancelAnimationFrame(frame);
    };
  }, []);

  function duck() {
    const body = duckRef.current;
    if (!body || body.getAnimations().length > 0 || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const down = { translate: "0 100%" };
    body.animate(
      [
        { translate: "0 0", easing: "cubic-bezier(0.4, 0, 1, 1)" },
        { ...down, offset: 0.2 },
        { ...down, offset: 0.6, easing: "cubic-bezier(0.34, 1.4, 0.64, 1)" },
        { translate: "0 0" },
      ],
      { duration: 1100 },
    );
  }

  return (
    <div ref={rootRef} aria-hidden className="reader" onClick={duck}>
      <div className="reader-behind">
        <div ref={duckRef}>
          <svg viewBox="0 0 104 76" className="reader-body">
            <defs>
              <linearGradient id="reader-skin" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stopColor="#fff" />
                <stop offset="1" stopColor="#cdd5ff" />
              </linearGradient>
              <clipPath id="reader-glass">
                <circle cx="67" cy="41" r="18.5" />
              </clipPath>
            </defs>
            <g className="reader-head">
              <rect x="14" y="9" width="70" height="96" rx="20" fill="url(#reader-skin)" />
              {/* The lines of the mark, as on a frame of film. */}
              <path d="M14 23h36M62 66h22" stroke="#2a3fb8" strokeOpacity=".3" strokeWidth="3" />
              <g data-eye className="reader-eye">
                <ellipse className="reader-pupil" cx="34" cy="42" rx="4" ry="5.6" fill="#10142e" />
              </g>
              <path d="M39 57q4.5 3.6 9 .6" fill="none" stroke="#10142e" strokeWidth="2.4" strokeLinecap="round" />
              {/* The glass, and the eye that it makes large. */}
              <path d="M80 55l12 17" stroke="#2a3fb8" strokeWidth="7" strokeLinecap="round" />
              <circle cx="67" cy="41" r="18.5" fill="#f4f6ff" />
              <g clipPath="url(#reader-glass)">
                <g data-eye className="reader-eye">
                  <g className="reader-pupil reader-pupil-large">
                    <ellipse cx="67" cy="41" rx="8.6" ry="11" fill="#10142e" />
                    <circle cx="70.2" cy="36.6" r="2.7" fill="#fff" />
                  </g>
                </g>
                <path d="M53 35q4-9 12-10" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
              </g>
              <circle cx="67" cy="41" r="18.5" fill="none" stroke="#2a3fb8" strokeWidth="4.5" />
            </g>
          </svg>
        </div>
      </div>
      <span className="reader-paw" />
      <span className="reader-paw" />
    </div>
  );
}
