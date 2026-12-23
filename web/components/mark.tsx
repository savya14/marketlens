import { cn } from "@/lib/utils";

/**
 * The mark: an aperture over a few lines of text, one of them bright. The two dim lines run out of
 * the frame. Drawn on a grid of 16, so its lines are sharp at the size of a browser tab. app/icon.svg
 * is the same drawing (a test compares them).
 */
export const MARK = {
  frame: "M4 0h8a4 4 0 0 1 4 4v8a4 4 0 0 1-4 4H4a4 4 0 0 1-4-4V4a4 4 0 0 1 4-4Z",
  bright: "M3 7h10v2H3z",
  dim: "M0 4h10v1H0zM6 11h10v1H6z",
};

/** `inverted` is for the film: a white frame with the lines in the colour behind it. */
export function Mark({ className, inverted = false }: { className?: string; inverted?: boolean }) {
  const lines = inverted ? "fill-film-lit" : "fill-on-film-deep";
  return (
    <svg
      aria-hidden
      width="24"
      height="24"
      viewBox="0 0 16 16"
      className={cn("size-6 shrink-0", className)}
    >
      <path d={MARK.frame} className={inverted ? "fill-on-film-deep" : "fill-mark"} />
      <path d={MARK.bright} className={lines} />
      <path d={MARK.dim} className={cn(lines, "opacity-50")} />
    </svg>
  );
}
