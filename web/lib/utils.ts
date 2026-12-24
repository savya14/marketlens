import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/** The names of app/globals.css. Without them `text-ink` and `text-caption` would replace each other. */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: [
        "axis",
        "tag",
        "micro",
        "caption",
        "sm",
        "base",
        "lead",
        "filing",
        "heading",
        "figure",
        "count",
        "title",
        "number",
        "sentence",
        "section",
        "hero",
      ],
      radius: ["control", "row", "panel", "window"],
      shadow: ["card", "float", "window"],
      container: ["app", "show", "text", "reading"],
      ease: ["lens", "pop", "rise"],
      font: ["display"],
    },
  },
});

/** Join class names; a later Tailwind class wins over an earlier one for the same property. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
