/** How much of a part must be in the window before it begins. */
const ENOUGH = 0.2;

/**
 * Marks what comes into view: `data-seen` from then on, which starts what arrives once, and `data-away` while it
 * is out of view, which stops what is endless. The stylesheets do the rest.
 */
export function watchEntrances(parts: Iterable<Element>): () => void {
  const watcher = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) target.setAttribute("data-seen", "");
        target.toggleAttribute("data-away", !isIntersecting);
      }
    },
    { threshold: ENOUGH },
  );
  for (const part of parts) watcher.observe(part);
  return () => watcher.disconnect();
}
