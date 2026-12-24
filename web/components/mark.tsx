import { cn } from "@/lib/utils";

/**
 * The mark: three pages that make room for one round lens, in our blue, on a grid of 94. On a dark page this blue would
 * hardly be seen, so there it is a tile with the mark in white, as in the tab (app/icon.svg; a test compares them).
 */
export const MARK = {
  pages:
    "M20 0H25A6 6 0 0 1 31 6V25A6 6 0 0 1 25 31H6A6 6 0 0 1 0 25V20A20 20 0 0 1 20 0ZM45 0H74A20 20 0 0 1 94 20V24.5A5 5 0 0 1 85.96 28.47A41 41 0 0 0 45.85 22.9A5 5 0 0 1 39 18.26V6A6 6 0 0 1 45 0ZM0 45V74A20 20 0 0 0 20 94H24.5A5 5 0 0 0 28.47 85.96A41 41 0 0 1 22.9 45.85A5 5 0 0 0 18.26 39H6A6 6 0 0 0 0 45Z",
  lens: "M94 61A33 33 0 1 1 28 61A33 33 0 1 1 94 61Z",
};

/** `inverted` is for the film: white. */
export function Mark({ className, inverted = false }: { className?: string; inverted?: boolean }) {
  return (
    <svg
      aria-hidden
      width="24"
      height="24"
      viewBox="0 0 94 94"
      className={cn("size-6 shrink-0", inverted ? "fill-on-film-deep" : "fill-mark", className)}
    >
      {!inverted && <rect width="94" height="94" rx="23" className="hidden fill-mark-tile dark:block" />}
      <g className={cn(!inverted && "dark:[transform:translate(12.5px,12.5px)_scale(0.734)]")}>
        <path d={MARK.pages} />
        <path d={MARK.lens} />
      </g>
    </svg>
  );
}
