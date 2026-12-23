/**
 * Tells the page how far down a text has been on the screen, as `--read` (0 to 1) of the element with
 * `data-reader`, and how much of it is loaded, as `--loaded`. Both are parts of the whole section, so
 * the end of what is loaded is not the end. Variables, because the marks are drawn in other places than
 * the text, and nothing has to render again while the page scrolls.
 */
export function followReading(text: HTMLElement, loaded: number): () => void {
  const reader = text.closest<HTMLElement>("[data-reader]");
  if (!reader) return () => {};
  const note = reader.querySelector("[data-read]");
  let frame = 0;

  function measure() {
    frame = 0;
    const { top, height } = text.getBoundingClientRect();
    const seen = Math.min(1, Math.max(0, (window.innerHeight - top) / height));
    const read = seen * loaded;
    reader?.style.setProperty("--read", read.toFixed(4));
    if (note) note.textContent = `${Math.round(read * 100)}% read`;
  }

  function onMove() {
    frame ||= requestAnimationFrame(measure);
  }

  reader.style.setProperty("--loaded", loaded.toFixed(4));
  measure();
  window.addEventListener("scroll", onMove, { passive: true });
  window.addEventListener("resize", onMove);
  return () => {
    cancelAnimationFrame(frame);
    window.removeEventListener("scroll", onMove);
    window.removeEventListener("resize", onMove);
  };
}
