import { Section } from "./section";

const MISSING = [
  ["No share prices", "It has what companies file, and a filing has no price."],
  ["No answers to questions", "A report can be read and searched here, but not asked."],
  ["No advice", "No score, no rating and no opinion on what to buy or sell."],
] as const;

/** The next two stages of docs/PRD.md, section 10. Without dates: they are plans. */
const NEXT = [
  [
    "Answers from the filings",
    "Ask a question about a company and get an answer that names the passages it is taken from, together with a published test of how often such answers are right.",
  ],
  [
    "The page of a stock",
    "Prices, key facts, earnings and what changed since the last report, for about 500 companies.",
  ],
] as const;

export function NotYet() {
  return (
    <Section id="not-yet" title="What it does not do yet">
      <div className="mt-14 grid gap-x-12 gap-y-14 lg:mt-20 lg:grid-cols-2">
        <ul>
          {MISSING.map(([what, why]) => (
            <li key={what} className="border-t border-line py-5">
              <h3 className="text-figure font-semibold">{what}</h3>
              <p className="mt-1 text-ink-2">{why}</p>
            </li>
          ))}
        </ul>
        <div>
          <h3 className="border-t border-line pt-5 text-heading font-semibold">What comes next</h3>
          <ul className="mt-3 space-y-7">
            {NEXT.map(([what, about]) => (
              <li key={what}>
                <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-medium">
                  {what}
                  <span className="rounded-control border border-dashed border-control px-2 text-micro leading-5 text-ink-2">
                    Not built
                  </span>
                </p>
                <p className="mt-1 text-ink-2">{about}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Section>
  );
}
