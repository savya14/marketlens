import { cn } from "@/lib/utils";

/**
 * A place for something that the browser is still fetching. It has the measures of what will be there,
 * so nothing moves when it comes.
 */
export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cn("block animate-wait rounded-[3px] bg-line", className)} />;
}
