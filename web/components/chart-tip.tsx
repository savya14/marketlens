/** What the small label of a dotted chart says: what it is about, its colour and name, and the number. */
export function TipBody({ title, name, text, pale }: { title: string; name: string; text: string; pale?: boolean }) {
  return (
    <>
      <span className="block text-ink-2">{title}</span>
      <span className="mt-0.5 flex items-center gap-1.5 text-micro/4">
        <span className={`size-2 shrink-0 rounded-[1px] ${pale ? "bg-(--dots-pale)" : "bg-(--dots)"}`} />
        <span className="text-ink-2">{name}</span>
        <span className="ml-auto pl-2 tabular-nums">{text}</span>
      </span>
    </>
  );
}
