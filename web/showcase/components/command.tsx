import { CopyIconButton } from "@/components/copy-button";
import { cn } from "@/lib/utils";

/** A command for the terminal, all of it, with a button that copies it. */
export function Command({ text, label, className }: { text: string; label: string; className?: string }) {
  return (
    <div className={cn("flex items-start gap-2 rounded-window bg-well py-1.5 pr-1.5 pl-4", className)}>
      <span aria-hidden className="py-1.5 font-mono text-caption/6 text-film select-none">
        $
      </span>
      <pre className="min-w-0 flex-1 py-1.5 font-mono text-caption/6 wrap-anywhere whitespace-pre-wrap">
        <code>{text}</code>
      </pre>
      <CopyIconButton text={text} label={label} className="size-9 shrink-0 noscript:hidden pointer-coarse:size-11" />
    </div>
  );
}
