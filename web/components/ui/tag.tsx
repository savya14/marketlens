import { cn } from "@/lib/utils";

/** The ticker on a small plate: the place that a logo would have, if it were ours to show. */
export function Ticker({ children, className }: { children: string; className?: string }) {
  return (
    <span
      data-plate=""
      className={cn(
        "inline-flex h-8.5 w-13 shrink-0 items-center justify-center rounded-control border border-line bg-band text-micro font-semibold tracking-tight text-ink",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** The form of a filing. An annual report is in the film colour, because it is what most people look for. */
export function FormTag({ form, className }: { form: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center rounded-control px-2 text-micro font-medium whitespace-nowrap",
        form === "10-K" ? "bg-film-soft text-film" : "bg-well text-ink-2",
        className,
      )}
    >
      {form}
    </span>
  );
}
