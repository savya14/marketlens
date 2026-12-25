import { type RefObject, useEffect, useRef } from "react";

/**
 * For a field that listens while the visitor types. The page can be seen and typed into before its scripts have
 * loaded, and the browser puts a text back when somebody returns to a page. `read` gets that text once, at the
 * start; React itself never tells of it.
 */
export function useEarlyText(ref: RefObject<HTMLInputElement | null>, read: (text: string) => void): void {
  const first = useRef(read);
  useEffect(() => {
    const text = ref.current?.value;
    if (text) first.current(text);
  }, [ref]);
}

/** The same for a list of choices: `shown` is what the page itself had chosen. */
export function useEarlyChoice(
  ref: RefObject<HTMLSelectElement | null>,
  shown: string,
  read: (choice: string) => void,
): void {
  const first = useRef({ shown, read });
  useEffect(() => {
    const choice = ref.current?.value;
    if (choice !== undefined && choice !== first.current.shown) first.current.read(choice);
  }, [ref]);
}
