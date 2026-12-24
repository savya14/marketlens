import type { CSSProperties } from "react";

export type Figure = {
  name: string;
  value: string;
  /** What stands small beside the value: "50 in 11 sectors". */
  of?: string;
  note: string;
};

/** What there is, counted: a few large numbers in one frame, divided by hairlines. */
export function FigureStrip({ figures }: { figures: Figure[] }) {
  return (
    // The lines between the figures are the ground that shows between them.
    <dl
      style={{ "--count": figures.length } as CSSProperties}
      className="panel grid grid-cols-2 gap-px overflow-clip bg-line @3xl/main:grid-cols-[repeat(var(--count),minmax(0,1fr))]"
    >
      {figures.map(({ name, value, of, note }) => (
        <div
          key={name}
          className="flex flex-col bg-card p-4 last:odd:col-span-2 @3xl/main:last:odd:col-span-1"
        >
          <dt className="order-2 mt-1 text-caption/4 font-medium">{name}</dt>
          <dd className="order-1 font-display text-[1.625rem] leading-none whitespace-nowrap @xl/main:text-count @3xl/main:text-[1.375rem] @5xl/main:text-count">
            {value}
            {of && <span className="ml-1.5 text-[0.55em]">{of}</span>}
          </dd>
          <dd className="order-3 mt-0.75 text-micro/4.5 text-pretty text-ink-3">{note}</dd>
        </div>
      ))}
    </dl>
  );
}
