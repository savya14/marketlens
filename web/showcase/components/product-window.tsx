import { ComparisonFigure } from "@/components/comparison-figure";
import { CompanyOpening } from "@/components/company-header";
import { KeyFinancials } from "@/components/key-financials";
import { ArrowIcon } from "@/components/icons";
import { ALONE, TextLink } from "@/components/text-link";
import { assignSlots } from "@/lib/compare";
import { cn } from "@/lib/utils";

import { comparisonOf, type Story } from "../lib/story";

const VIEWS = [
  ["overview", "Overview"],
  ["compare", "Compare"],
] as const;

/**
 * The page of the company, in a window that rises out of the film. It is made of the parts that the page
 * itself is made of, and it works: receipts open, and the two views switch. They are radio buttons in the
 * look of the page's tabs, so this needs no JavaScript either.
 */
export async function ProductWindow({
  story: { company, metrics },
  reports,
}: {
  story: Story;
  reports: ReadonlySet<string>;
}) {
  const compared = await comparisonOf("revenue");
  const views = VIEWS.filter(([name]) => name === "overview" || compared);
  return (
    <section
      aria-labelledby="window"
      className="relative mx-auto -mt-24 w-full max-w-show px-2 sm:px-6 lg:-mt-32 lg:px-8"
    >
      <div className="group/window rounded-window border border-line bg-bg shadow-float">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 pt-5 sm:px-8 sm:pt-7">
          <h2 id="window" className="text-title font-semibold">
            {company.name ?? company.ticker}{" "}
            <span className="font-normal text-ink-3">{company.ticker}</span>
          </h2>
          <TextLink
            href={`/companies/${company.ticker}`}
            className={cn(ALONE, "inline-flex items-center gap-1.5 text-sm font-medium no-underline")}
          >
            Open this page
            <ArrowIcon />
          </TextLink>
        </div>
        <fieldset className="border-b border-line px-4 sm:px-8">
          <legend className="sr-only">What the window shows</legend>
          <div className="-mx-3 mt-3 flex h-(--tabs)">
            {views.map(([name, label], at) => (
              <label
                key={name}
                className="relative flex h-full cursor-pointer items-center rounded-control px-3 text-sm font-medium text-ink-2 transition-colors after:absolute after:inset-x-3 after:-bottom-px after:h-0.5 after:bg-film after:opacity-0 hover:text-ink has-checked:text-ink has-checked:after:opacity-100 has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-(--focus)"
              >
                <input
                  type="radio"
                  name="window"
                  value={name}
                  defaultChecked={at === 0}
                  className="sr-only"
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        {/* On a phone the window is for a first look: three of the charts, and all six in the table. */}
        <div className="px-4 pb-6 group-has-[[value=compare]:checked]/window:hidden sm:px-8 sm:pb-8 max-sm:[&_dl]:hidden max-sm:[&_figure:nth-child(n+4)]:hidden">
          <CompanyOpening company={company} metrics={metrics} reports={reports} />
          <KeyFinancials metrics={metrics} reports={reports} />
        </div>
        {compared && (
          <div className="hidden px-4 py-8 group-has-[[value=compare]:checked]/window:block sm:px-8">
            <ComparisonFigure
              comparison={compared.comparison}
              slots={assignSlots({}, compared.tickers)}
              reports={reports}
            />
          </div>
        )}
      </div>
      <p className="mt-4 px-2 text-center text-caption text-ink-2">
        From the page of one company. Not a picture: every number in it opens its receipt.
      </p>
    </section>
  );
}
