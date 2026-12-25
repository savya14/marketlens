"use client"; // It follows the pointer and the focus.

import { useEffect, useRef, useState } from "react";

/** In a narrow sidebar the name of the icon that is pointed at, or has the focus, stands beside it. */
export function SideNames() {
  const [shown, setShown] = useState<{ name: string; left: number; top: number }>();
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const side = ref.current?.closest("header");
    if (!side) return;
    const hide = () => setShown(undefined);
    const show = ({ target, type }: Event) => {
      const element = (target as Element).closest<HTMLElement>("a, button");
      const wide = !document.documentElement.matches("[data-sidebar=narrow]") || window.innerWidth < 1024;
      if (!element || wide || (type === "focusin" && !element.matches(":focus-visible"))) return hide();
      const { right, top, height } = element.getBoundingClientRect();
      const name = element.dataset.name ?? element.innerText.trim();
      setShown(name ? { name, left: right + 14, top: top + height / 2 } : undefined);
    };
    const stop = new AbortController();
    for (const type of ["pointerover", "focusin"]) side.addEventListener(type, show, stop);
    for (const type of ["pointerleave", "focusout", "click"]) side.addEventListener(type, hide, stop);
    side.addEventListener("scroll", hide, { signal: stop.signal, capture: true, passive: true });
    return () => stop.abort();
  }, []);

  return (
    <span ref={ref} aria-hidden>
      {shown && (
        <span
          data-side-name=""
          className="pointer-events-none fixed z-50 -translate-y-1/2 rounded-control bg-ink px-2 py-1 text-caption font-medium whitespace-nowrap text-bg transition-opacity starting:opacity-0"
          style={{ left: shown.left, top: shown.top }}
        >
          {shown.name}
        </span>
      )}
    </span>
  );
}
