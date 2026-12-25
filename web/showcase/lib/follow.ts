import { goneThrough, revealAt, sentenceOpacity, sentencesAt } from "./scroll";

/**
 * The parts of the start page that follow the scroll. There is one listener for all of them: it reads how
 * far the page has gone and writes a few CSS variables. Where everything is, it measures when the page
 * opens and when a size changes, never while it scrolls. Without it the page is complete, in its last state.
 */

type Part = { measure: () => void; move: (y: number) => void };

const find = (inside: HTMLElement, part: string) =>
  inside.querySelector<HTMLElement>(`[data-part="${part}"]`);

const topOf = (element: HTMLElement) => element.getBoundingClientRect().top + window.scrollY;

/** Two sentences on a stage that stands still; each lights up in its half of the way. */
function sentences(section: HTMLElement): Part {
  const stage = find(section, "stage");
  const all = [...section.querySelectorAll<HTMLElement>("[data-sentence]")];
  let [top, room, view] = [0, 0, 1];
  return {
    measure() {
      top = topOf(section);
      view = stage?.offsetHeight ?? 1;
      room = section.offsetHeight - view;
    },
    move(y) {
      const progress = sentencesAt(y, top, room, view);
      for (const [at, sentence] of all.entries()) {
        sentence.style.setProperty("--lit", sentenceOpacity(progress, at).toFixed(3));
      }
    },
  };
}

/** How far down the window the line of the timeline is drawn. */
const FRONT = 0.6;

/**
 * The pipeline. On a stage the track moves sideways, and a second value draws the lines. As a list, one
 * value fills the line from top to bottom. The stylesheet decides which of the two it is (`--moves`), and
 * moves the track without this script where the browser can (pipeline.css).
 */
function pipeline(section: HTMLElement): Part {
  const [stage, track, lines, list, rail, ends] = [
    "stage",
    "track",
    "lines",
    "list",
    "rail",
    "ends",
  ].map((part) => find(section, part));
  const dots = [...section.querySelectorAll<HTMLElement>('[data-part="dot"]')];
  /** What reads `--front`: these few elements and not the whole section, which would have to be looked at again. */
  let drawn: (HTMLElement | null | undefined)[] = [];
  let sideways = false;
  let movesItself = false;
  let [top, room, view, unit] = [0, 0, 1, 1];

  // The stage cuts off what is outside, and a browser cannot scroll it to the element that gets the focus.
  section.addEventListener("focusin", ({ target }) => {
    if (!sideways || !(target instanceof HTMLElement) || !target.matches(":focus-visible")) return;
    const box = target.getBoundingClientRect();
    if (box.left >= 0 && box.right <= view && topOf(section) <= window.scrollY) return;
    const start = track?.getBoundingClientRect().left ?? 0;
    const along = box.left - start + box.width / 2 - view / 2;
    window.scrollTo({ top: top + Math.min(Math.max(along, 0), room), behavior: "instant" });
  });

  return {
    measure() {
      sideways = getComputedStyle(section).getPropertyValue("--moves").trim() === "sideways";
      if (sideways) {
        top = topOf(section);
        room = section.offsetHeight - (stage?.offsetHeight ?? 0);
        view = section.offsetWidth;
        unit = (track?.getBoundingClientRect().width ?? 1) / Number(track?.dataset.units ?? 1);
        drawn = [lines, ends];
        movesItself = !!track && getComputedStyle(track).animationName !== "none";
        return;
      }
      if (!list || !rail || !ends) return;
      top = topOf(list);
      const length = rail.offsetHeight;
      const places = dots.map((dot) => topOf(dot.parentElement ?? dot) - top);
      rail.style.setProperty("--length", String(length));
      ends.style.setProperty("--at", String(length));
      for (const [at, dot] of dots.entries()) dot.style.setProperty("--at", String(places[at]));
      drawn = [rail, ...dots, ends];
    },
    move(y) {
      let front = y + FRONT * window.innerHeight - top;
      if (sideways) {
        const gone = goneThrough(y, top, room);
        if (!movesItself) track?.style.setProperty("--shift", `${-gone}px`);
        front = revealAt(gone, room, view) / unit;
      }
      for (const element of drawn) element?.style.setProperty("--front", front.toFixed(2));
    },
  };
}

const PARTS: Record<string, (section: HTMLElement) => Part> = { sentences, pipeline };

/** Starts to follow; the answer stops it. */
export function followScroll(page: HTMLElement): () => void {
  const parts = [...page.querySelectorAll<HTMLElement>("[data-follows]")].flatMap((section) => {
    const part = PARTS[section.dataset.follows ?? ""];
    return part ? part(section) : [];
  });
  let frame = 0;
  const move = () => {
    frame = 0;
    for (const part of parts) part.move(window.scrollY);
  };
  const follow = () => {
    frame ||= requestAnimationFrame(move);
  };
  const measure = () => {
    for (const part of parts) part.measure();
    move();
  };
  // A part further up that is drawn for the first time can change its height, and everything below moves.
  const sizes = new ResizeObserver(measure);
  sizes.observe(page);
  window.addEventListener("scroll", follow, { passive: true });
  window.addEventListener("resize", measure);
  measure();
  return () => {
    cancelAnimationFrame(frame);
    sizes.disconnect();
    window.removeEventListener("scroll", follow);
    window.removeEventListener("resize", measure);
  };
}
