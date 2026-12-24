import { Section, SectionHead } from "./section";

const MISSING = [
  ["No share prices", "It has what companies file, and a filing has no price."],
  ["No answers to questions", "A report can be read and searched here, but not asked."],
  ["No advice", "No score, no rating and no opinion on what to buy or sell."],
] as const;

/** The next two stages of docs/PRD.md, section 8. Without dates: they are plans. */
const NEXT = [
  [
    "Answers from the filings",
    "Ask about a company and get an answer that names the passages it is taken from, with a published test of how often such answers are right.",
  ],
  [
    "The page of a stock",
    "Prices, key facts, earnings and what changed since the last report, for about 500 companies.",
  ],
] as const;

/** What is missing, in large type; what is planned stands in dashed frames, because it is not there. */
export function NotYet() {
  return (
    <Section id="not-yet" onBand tall="[--tall:820px] sm:[--tall:790px] lg:[--tall:760px]">
      <div className="grid gap-x-12 gap-y-10 lg:grid-cols-[5fr_8fr]">
        <SectionHead id="not-yet" lines={["What it does", "not do yet"]} />
        <div>
          <ul className="border-b border-line">
            {MISSING.map(([what, why]) => (
              <li
                key={what}
                className="grid gap-x-6 gap-y-1 border-t border-line py-4 sm:grid-cols-2 sm:items-baseline lg:py-6"
              >
                <h3 className="font-display text-title">{what}</h3>
                <p className="text-ink-2">{why}</p>
              </li>
            ))}
          </ul>
          <h3 className="mt-9 text-base font-medium sm:mt-12">What comes next</h3>
          <ul className="mt-4 grid gap-3.5 max-sm:-mx-(--gutter) max-sm:side-by-side max-sm:auto-cols-[82%] max-sm:grid-flow-col max-sm:px-(--gutter) sm:grid-cols-2">
            {NEXT.map(([what, about]) => (
              <li key={what} className="rounded-window border border-dashed border-control p-5">
                <p className="flex flex-wrap items-center justify-between gap-2 text-base font-medium">
                  {what}
                  <span className="rounded-control bg-well px-2 text-micro leading-5 font-normal text-ink-2">
                    Not built
                  </span>
                </p>
                <p className="mt-2 text-sm text-ink-2">{about}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}
