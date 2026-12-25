/**
 * The headline of the start page types itself, once in a session. The page is complete without it: a refresh, a
 * visitor who comes back and a browser without storage see the whole headline at once.
 *
 * `playOnce` also runs as text in the page, before the first paint (components/hero.tsx). So everything that it uses
 * has to be inside of it.
 */

/** GitHub Pages gives all projects of one account the same storage, so the name says whose it is. */
const PLAYED = "marketlens-intro";

/** All of it, in milliseconds; app/hero.css has the moment of each letter. */
const LENGTH = 1100;

/** Lets the headline type itself, if it has not been seen, until its end or until the visitor does anything. */
export function playOnce(hero: HTMLElement, played: string, length: number) {
  try {
    const seen = sessionStorage.getItem(played) !== null;
    sessionStorage.setItem(played, "1");
    if (seen || location.hash || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  } catch {
    return; // storage is closed
  }
  hero.dataset.intro = "";
  const signs = ["pointerdown", "touchstart", "wheel", "scroll", "keydown"];
  const end = () => {
    delete hero.dataset.intro;
    for (const sign of signs) removeEventListener(sign, end);
  };
  for (const sign of signs) addEventListener(sign, end, { passive: true });
  setTimeout(end, length);
}

/** Whoever comes from another page of the site does not wait for the headline. */
export function markPlayed() {
  try {
    sessionStorage.setItem(PLAYED, "1");
  } catch {
    // Storage is closed: the headline never types itself then.
  }
}

/** The first thing in the hero. */
export const INTRO_SCRIPT = `(${playOnce})(document.currentScript.parentElement,"${PLAYED}",${LENGTH})`;
