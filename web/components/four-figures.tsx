export type Figure = { name: string; value: string; note: string };

/** What there is, counted: a few large numbers in one frame, divided by hairlines. */
export function FourFigures({ figures }: { figures: Figure[] }) {
  return (
    // The lines between the figures are the ground that shows between them.
    <dl className="panel grid grid-cols-2 gap-px overflow-clip bg-line @3xl/main:grid-cols-4">
      {figures.map(({ name, value, note }) => (
        <div key={name} className="flex flex-col bg-card px-4 py-3.5">
          <dt className="text-sm text-ink-2">{name}</dt>
          <dd className="mt-1 text-heading font-medium @xl/main:text-figure">{value}</dd>
          <dd className="mt-1 text-caption text-pretty text-ink-3">{note}</dd>
        </div>
      ))}
    </dl>
  );
}
