/** How much of a part must be in the window before it begins: most of what it shows is then in view. */
const ENOUGH = 0.5;

/** Whether so much of a part can be seen that it may begin. A part higher than the window is never seen as a whole. */
export const mayBegin = (seen: number, height: number, view: number): boolean =>
  seen >= ENOUGH * Math.min(height, view);

/**
 * Marks what comes into view: `data-seen` from then on, which starts what arrives once, and `data-away` while nothing
 * of it is in view, which stops what is endless. The stylesheets do the rest.
 */
export function watchEntrances(parts: Iterable<Element>): () => void {
  const watcher = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting, intersectionRect, boundingClientRect } of entries) {
        if (mayBegin(intersectionRect.height, boundingClientRect.height, window.innerHeight))
          target.setAttribute("data-seen", "");
        target.toggleAttribute("data-away", !isIntersecting);
      }
    },
    { threshold: [0, 0.25, ENOUGH, 0.75] },
  );
  for (const part of parts) watcher.observe(part);
  return () => watcher.disconnect();
}
