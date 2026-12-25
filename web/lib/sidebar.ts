/** Whether the sidebar is narrow, with its icons only: the visitor's choice, kept in this browser. */
const KEY = "marketlens-sidebar";
const NARROW = "narrow";

/** Runs before the first paint like the script of the theme (lib/theme.ts), so the page never jumps. */
export const SIDEBAR_SCRIPT = `try{if(localStorage.getItem("${KEY}")==="${NARROW}")document.documentElement.dataset.sidebar="${NARROW}"}catch(e){}`;

export function sidebarIsNarrow(): boolean {
  try {
    return localStorage.getItem(KEY) === NARROW;
  } catch {
    return false; // storage is closed
  }
}

export function setSidebar(root: HTMLElement, narrow: boolean): void {
  if (narrow) root.dataset.sidebar = NARROW;
  else delete root.dataset.sidebar;
  try {
    if (narrow) localStorage.setItem(KEY, NARROW);
    else localStorage.removeItem(KEY);
  } catch {
    // It holds until the page is left.
  }
}
