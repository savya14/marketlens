import { SecLink } from "@/components/text-link";
import { formatCount, formatDate } from "@/lib/format";

import { ALL_GAPS, type Gap, GAPS, GAPS_ON } from "../lib/gaps";
import { Section } from "./section";

/** What is wrong, as openly as what works. */
export function Gaps() {
  return (
    <Section
      id="gaps"
      title="What it gets wrong"
      lead={`Mistakes that are in the data on ${formatDate(GAPS_ON)}. Each one stays on this list until it is corrected.`}
    >
      <ul className="mt-14 grid gap-x-12 gap-y-12 lg:mt-20 lg:grid-cols-3">
        {GAPS.map((gap) => (
          <li key={gap.title} className="border-t-2 border-note pt-6">
            <figure className="flex flex-col">
              <div className="flex h-20 items-center lg:h-24">
                <Exhibit exhibit={gap.exhibit} />
              </div>
              <figcaption className="text-caption text-ink-3 lg:min-h-10">{gap.exhibit.caption}</figcaption>
            </figure>
            <h3 className="mt-6 text-heading font-semibold text-balance">{gap.title}</h3>
            <p className="mt-2 text-ink-2">
              {gap.text}{" "}
              {gap.source && <SecLink href={gap.source.href}>{gap.source.text}</SecLink>}
            </p>
          </li>
        ))}
      </ul>
      <p className="mt-12 text-ink-2">
        These are three of them. <SecLink href={ALL_GAPS}>The full list</SecLink> is in the
        project&apos;s documents.
      </p>
    </Section>
  );
}

function Exhibit({ exhibit }: { exhibit: Gap["exhibit"] }) {
  switch (exhibit.kind) {
    case "figure":
      return (
        <p className="text-title font-semibold">
          <span className="rounded-[2px] bg-note-soft px-2 py-0.5 text-note">{exhibit.figure}</span>
        </p>
      );
    case "missing": {
      const { have, missing } = exhibit;
      return (
        <div className="w-full text-caption tabular-nums">
          <div className="flex h-7 gap-0.5">
            <span className="rounded-l-[2px] bg-mute" style={{ flexGrow: have }} />
            <span
              className="rounded-r-[2px] border-2 border-dashed border-note bg-note-soft"
              style={{ flexGrow: missing }}
            />
          </div>
          <div className="mt-1.5 flex gap-0.5">
            <span className="basis-0" style={{ flexGrow: have }}>
              {formatCount(have)}
            </span>
            <span className="basis-0 text-note" style={{ flexGrow: missing }}>
              {formatCount(missing)}
            </span>
          </div>
        </div>
      );
    }
    case "line":
      return (
        <p className="w-full overflow-hidden rounded-control bg-note-soft px-3 py-2.5 font-serif text-lead whitespace-nowrap text-ink">
          {exhibit.line}
        </p>
      );
  }
}
