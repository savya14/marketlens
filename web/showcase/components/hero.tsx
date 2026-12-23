import type { Listed } from "@/components/company-picker";
import { ArrowIcon } from "@/components/icons";
import { TextLink } from "@/components/text-link";

import type { Story } from "../lib/story";
import { HeroSearch } from "./hero-search";
import { Lens } from "./lens";

/**
 * The film, what we do in one sentence, and the search. `story` is what the lens shows. The ground is a layer
 * of its own and not a background, because the film lies between it and the text; and the list of the search
 * lies above the window that comes next. Small words have a shade behind them, which calms the film. All these are
 * layers of the page's `isolate` around this and the window.
 */
export function Hero({ companies, story }: { companies: Listed[]; story: Story }) {
  return (
    <section
      aria-labelledby="headline"
      className="ground-film relative overflow-clip pt-24 pb-40 before:absolute before:inset-0 before:-z-20 before:bg-bg after:absolute after:inset-x-0 after:top-0 after:-z-5 after:h-28 after:bg-linear-to-b after:from-bg/90 after:to-transparent md:pt-32 dark:after:hidden lg:pb-56"
    >
      <div className="mx-auto grid max-w-show gap-x-14 gap-y-12 px-4 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,44%)] lg:px-8">
        <div>
          <h1 id="headline" className="max-w-[7em] text-hero font-semibold">
            See the filing behind every number.
          </h1>
          <p className="film-shade mt-6 max-w-md text-lead text-ink-2">
            Financials and reports of US companies, straight from their SEC filings. Free and open
            source.
          </p>
          <div className="mt-8 max-w-md">
            <div className="relative z-10 noscript:hidden">
              <HeroSearch companies={companies} />
            </div>
            <noscript>
              <p className="flex flex-wrap gap-x-5 gap-y-2 text-lead">
                {companies.map(({ ticker }) => (
                  <TextLink key={ticker} href={`/companies/${ticker}`}>
                    {ticker}
                  </TextLink>
                ))}
              </p>
            </noscript>
            <a
              href="#install"
              className="film-shade mt-3 inline-flex h-11 items-center gap-2 text-sm font-medium text-ink-2 transition-colors hover:text-ink"
            >
              Install the full app
              <ArrowIcon className="rotate-90" />
            </a>
          </div>
        </div>
        <div className="lg:pt-6">
          <Lens story={story} />
        </div>
      </div>
    </section>
  );
}
