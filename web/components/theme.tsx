"use client"; // The switch needs the browser; the script is only text.

import { useLayoutEffect } from "react";

import { MoonIcon, SunIcon } from "@/components/icons";
import { iconButton } from "@/components/ui/button";
import { wantsStillness } from "@/lib/motion";
import {
  choiceAfterSwitch,
  shownTheme,
  storedTheme,
  type Theme,
  THEME_KEY,
  THEME_SCRIPT,
} from "@/lib/theme";

/** The first thing in <head>: see THEME_SCRIPT. */
export function ThemeScript() {
  return <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />;
}

/** The theme that a click asked for, until the page has it. */
let coming: Theme | undefined;

/**
 * The choice is kept at the click, because the page may be left at once. Then all colours change together: the page as
 * it was fades over the new one, so nothing keeps the old ones longer.
 */
function switchTheme() {
  const root = document.documentElement;
  const systemIsDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const shown = coming ?? shownTheme(root, systemIsDark);
  const choice = choiceAfterSwitch(shown, systemIsDark);
  const next = shown === "dark" ? "light" : "dark";
  keep(choice);
  coming = next;
  const show = () => {
    if (choice === null) delete root.dataset.theme;
    else root.dataset.theme = choice;
    if (coming === next) coming = undefined;
  };
  if (!("startViewTransition" in document) || wantsStillness()) return show();
  root.dataset.motion = "theme";
  const transition = document.startViewTransition(show);
  transition.ready.catch(() => undefined); // another click was quicker
  void transition.finished.finally(() => {
    if (root.dataset.motion === "theme") delete root.dataset.motion;
  });
}

function keep(choice: Theme | null) {
  try {
    if (choice === null) localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, choice);
  } catch {
    // Storage is closed: the choice holds until the page is left.
  }
}

/** The server does not know the theme, so both faces are in the page and CSS shows one of them. */
export function ThemeSwitch({ className }: { className?: string }) {
  // Next.js builds the page for an unknown company in the browser, where the script never runs.
  useLayoutEffect(() => {
    const stored = storedTheme();
    if (stored !== null) document.documentElement.dataset.theme = stored;
  }, []);
  return (
    <button type="button" onClick={switchTheme} className={iconButton(className)}>
      <MoonIcon className="dark:hidden" />
      <span className="sr-only dark:hidden">Switch to the dark theme</span>
      <SunIcon className="hidden dark:block" />
      <span className="sr-only hidden dark:inline">Switch to the light theme</span>
    </button>
  );
}
