import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const BASE =
  "inline-flex items-center justify-center gap-2 rounded-panel text-sm font-medium whitespace-nowrap transition-[color,background-color,border-color,scale] active:scale-97 disabled:pointer-events-none disabled:opacity-50";

/** One primary button per view: the thing most people come for. */
const VARIANTS = {
  primary: "border border-film bg-film text-on-film hover:bg-film/88",
  outline: "border border-control bg-card text-ink hover:border-ink-2 hover:bg-well",
  /** For a link that looks like a button: its words are enough to know it by. */
  soft: "border border-line bg-card text-ink hover:border-control hover:bg-well",
  quiet: "text-ink-2 hover:bg-well hover:text-ink",
};
/** On a touch screen the main targets are 44 px high, whatever the size here. */
const SIZES = {
  default: "h-9 px-3 pointer-coarse:h-11 pointer-coarse:px-4",
  large: "h-11 px-5",
};

type Look = { variant?: keyof typeof VARIANTS; size?: keyof typeof SIZES };

/** The look of a button, also for a link that is the main action of its place. */
export function buttonStyle({ variant = "outline", size = "default" }: Look = {}, className?: string) {
  return cn(BASE, VARIANTS[variant], SIZES[size], className);
}

/** A square button with only an icon; its name is in the page for a screen reader. */
export function iconButton(className?: string) {
  return cn(BASE, VARIANTS.quiet, "size-9 pointer-coarse:size-11", className);
}

/** shadcn/ui's button with our looks. Its own variants need a package we do not have. */
export function Button({ className, variant, size, ...props }: ComponentProps<"button"> & Look) {
  return <button type="button" className={buttonStyle({ variant, size }, className)} {...props} />;
}
