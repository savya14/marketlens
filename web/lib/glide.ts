import { useLayoutEffect, useRef, useState } from "react";

import { SLIDE, wantsStillness } from "@/lib/motion";

export type Places = Record<string, number>;

/** `ease-lens` as a function: quick at the start, and slow where it arrives. */
export const ease = (part: number) => 1 - (1 - part) ** 4;

/** The places on the way from one state of a chart to the next. What is new is at its own place from the start. */
export function between(from: Places, to: Places, part: number): Places {
  return Object.fromEntries(
    Object.entries(to).map(([name, end]) => [name, (from[name] ?? end) + (end - (from[name] ?? end)) * part]),
  );
}

/**
 * The places of the shapes of a chart, which glide when they change. A change on the way goes on from where the shapes
 * are. They are numbers only for the drawing: no text is made from them.
 */
export function useGlide(target: Places): Places {
  const [shown, setShown] = useState(target);
  const now = useRef(target);
  const key = JSON.stringify(target);
  const last = useRef(key);

  useLayoutEffect(() => {
    if (last.current === key) return;
    last.current = key;
    const end: Places = JSON.parse(key);
    const from = now.current;
    const show = (places: Places) => {
      now.current = places;
      setShown(places);
    };
    if (wantsStillness()) return show(end);
    show(between(from, end, 0));
    let start: number | undefined;
    let frame = requestAnimationFrame(function step(time) {
      start ??= time;
      const part = Math.min((time - start) / SLIDE.duration, 1);
      show(part === 1 ? end : between(from, end, ease(part)));
      if (part < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [key]);

  // In the first render after a change, before the effect: the old places for what stays, its own for what is new.
  return last.current === key ? shown : between(now.current, target, 0);
}
