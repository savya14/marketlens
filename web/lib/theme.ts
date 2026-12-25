/** Light or dark: the system's choice until the visitor makes one, which is kept in this browser. */
export type Theme = "light" | "dark";

/** GitHub Pages gives all projects of one account the same storage, so the name says whose it is. */
export const THEME_KEY = "marketlens-theme";

/**
 * Runs before the first paint, so a stored choice never flashes. Storage can be closed (a private
 * window, a blocked site); the page then follows the system.
 */
export const THEME_SCRIPT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

/** What the visitor chose, if anything. */
export function storedTheme(): Theme | null {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    return stored === "light" || stored === "dark" ? stored : null;
  } catch {
    return null; // storage is closed
  }
}

/** The theme on the screen now. */
export function shownTheme(root: HTMLElement, systemIsDark: boolean): Theme {
  const chosen = root.dataset.theme;
  if (chosen === "light" || chosen === "dark") return chosen;
  return systemIsDark ? "dark" : "light";
}

/**
 * What to keep when the visitor switches: nothing if the new theme is the system's own. Going back to
 * it means following the system again, so no third button is needed for that.
 */
export function choiceAfterSwitch(shown: Theme, systemIsDark: boolean): Theme | null {
  const next = shown === "dark" ? "light" : "dark";
  return (next === "dark") === systemIsDark ? null : next;
}
