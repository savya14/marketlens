import type { ReactNode } from "react";

import { formatDate, formatExact, formatValue, MINUS } from "@/lib/format";
import { packReceipt, type ReceiptSubject } from "@/lib/receipt";
import { cn } from "@/lib/utils";

/**
 * A value as a link to the filing it came from. It carries what its receipt needs, and `ReceiptLayer`
 * shows it; without JavaScript it is still the link, with every digit in its title.
 */
export function ValueLink({
  children,
  className,
  ...subject
}: ReceiptSubject & { children?: ReactNode; className?: string }) {
  const { value } = subject;
  const shown = formatValue(value.value, value.unit);
  const counted =
    value.count_date !== null && value.count_date !== value.period_end
      ? `, counted ${formatDate(value.count_date)}`
      : "";
  return (
    <a
      href={value.source_url}
      target="_blank"
      rel="noreferrer"
      title={formatExact(value.value, value.unit) + counted}
      data-receipt={packReceipt(subject)}
      className={cn(
        // The link itself is as large as the digits; what can be hit is larger.
        "relative whitespace-nowrap text-ink tabular-nums underline decoration-film/45 decoration-1 underline-offset-4 transition-colors after:absolute after:-inset-x-2 after:-inset-y-1 pointer-coarse:after:-inset-y-3",
        "hover:text-film hover:decoration-film data-twin:bg-film-soft data-open:under-lens",
        shown.startsWith(MINUS) && "text-negative",
        className,
      )}
    >
      {children ?? shown}
    </a>
  );
}
