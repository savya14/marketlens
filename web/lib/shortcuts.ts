/** Where the choice "do not open with /" is kept. */
const SLASH_KEY = "marketlens-slash";

/**
 * A key without Ctrl or Cmd can be pressed by mistake, also by speech input, so the visitor can turn it
 * off (WCAG 2.1.4). It is on until then. Storage can be closed, for example in a private window.
 */
export function slashIsOn(): boolean {
  try {
    return localStorage.getItem(SLASH_KEY) !== "off";
  } catch {
    return true;
  }
}

export function setSlash(on: boolean): void {
  try {
    if (on) localStorage.removeItem(SLASH_KEY);
    else localStorage.setItem(SLASH_KEY, "off");
  } catch {
    // It holds until the page is left.
  }
}

/** Whether a key is meant for a field that has the focus, and not for the page. */
function isTyping(target: EventTarget | null): boolean {
  const element = target as Partial<HTMLElement> | null; // the page itself has no such methods
  return Boolean(
    element?.isContentEditable || element?.matches?.("input, textarea, select"),
  );
}

type Key = Pick<
  KeyboardEvent,
  "key" | "metaKey" | "ctrlKey" | "altKey" | "target" | "defaultPrevented"
>;

/** Whether a key asks for the search: Cmd K or Ctrl K anywhere, and "/" outside of a field. */
export function asksForSearch(event: Key, slash: boolean): boolean {
  if (event.defaultPrevented || event.altKey) return false;
  if (event.metaKey || event.ctrlKey) return event.key.toLowerCase() === "k";
  return slash && event.key === "/" && !isTyping(event.target);
}
