import { SecLink } from "@/components/text-link";
import { formatCount, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ALL_GAPS, type Gap, GAPS, GAPS_ON } from "../lib/gaps";
import { Section } from "./section";

/** What is wrong, as openly as what works: each mistake is a sentence in large type, and is shown. */
export function Gaps() {
  return (
    <Section
      id="gaps"
      title="What it gets wrong"
      lead={`Mistakes that are in the data on ${formatDate(GAPS_ON)}. Each one stays on this list until it is corrected.`}
    >
      <ul className="mt-12 lg:mt-20">
        {GAPS.map(({ title, text, source, exhibit }) => (
          <li
            key={title}
            className="grid grid-cols-1 gap-x-12 gap-y-7 border-t border-line py-9 lg:grid-cols-2 lg:items-center lg:py-12"
          >
            <div>
              <h3 className="text-figure font-semibold text-balance lg:text-title">{title}</h3>
              <p className="mt-3 max-w-lg text-ink-2">
                {text}{" "}
                {source && (
                  <SecLink href={source.href} className="whitespace-nowrap">
                    {source.text}
                  </SecLink>
                )}
              </p>
            </div>
            <figure>
              <Exhibit exhibit={exhibit} />
              <figcaption className="mt-3 text-caption text-ink-3">{exhibit.caption}</figcaption>
            </figure>
          </li>
        ))}
      </ul>
      <p className="border-t border-line pt-6 text-ink-2">
        These are three of them. <SecLink href={ALL_GAPS}>The full list</SecLink> is in the
        project&apos;s documents.
      </p>
    </Section>
  );
}

function Exhibit({ exhibit }: { exhibit: Gap["exhibit"] }) {
  if (exhibit.kind === "line") {
    return (
      <p className="overflow-hidden rounded-control bg-note-soft px-4 py-3.5 font-serif text-lead whitespace-nowrap text-ink sm:px-5 sm:py-5 sm:text-figure lg:text-heading xl:text-figure">
        {exhibit.line}
      </p>
    );
  }
  const { shown, missing } = exhibit;
  const open = Array.from({ length: missing.parts ?? 1 }, () => missing.share / (missing.parts ?? 1));
  return (
    // What we show, and beside it, open, what is missing. To scale.
    <div
      className="grid gap-1 text-heading font-semibold text-note tabular-nums sm:text-figure"
      style={{
        gridTemplateColumns: [shown.share, ...open].map((share) => `minmax(0, ${share}fr)`).join(" "),
      }}
    >
      <Part className="bg-note-soft">{shown.figure ?? formatCount(shown.share)}</Part>
      {open.map((share, at) => (
        <Part key={at} className="border-2 border-dashed border-note/70">
          {missing.parts ? "" : formatCount(share)}
        </Part>
      ))}
    </div>
  );
}

const Part = ({ className, children }: { className: string; children: string }) => (
  <span className={cn("flex h-14 items-center rounded-[2px] px-2.5 sm:h-18 sm:px-4", className)}>
    {children}
  </span>
);
