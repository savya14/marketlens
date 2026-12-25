import { formatDate } from "@/lib/format";

/** A date in a sentence. It never breaks between the month and the day. */
export function Day({ children: date }: { children: string }) {
  return (
    <time dateTime={date} className="whitespace-nowrap">
      {formatDate(date)}
    </time>
  );
}
