import { ALONE, SecLink, TextLink } from "@/components/text-link";

import { REPOSITORY } from "../lib/demo";
import { ALL_GAPS } from "../lib/gaps";

/** A thin strip of the film, and what must be said on every page. */
export function ShowcaseFooter({ data }: { data: string }) {
  return (
    <footer>
      <div aria-hidden className="film-strip h-14 bg-film-deep bg-cover bg-center sm:h-20" />
      <div className="mx-auto grid max-w-show gap-x-12 gap-y-6 px-4 py-8 text-caption sm:px-6 lg:grid-cols-[1fr_auto] lg:px-8">
        <div className="space-y-1 text-ink-2">
          {/* scripts/showcase.py looks for the first sentence on every page. */}
          <p>Research only, not investment advice. Data from SEC EDGAR filings.</p>
          <p>{data}</p>
        </div>
        <ul className="flex flex-wrap gap-x-6 gap-y-2 pointer-coarse:gap-y-7">
          <li>
            <TextLink href="/compare" className={ALONE}>
              Compare
            </TextLink>
          </li>
          <li>
            <TextLink href="/#install" className={ALONE}>
              Install the full app
            </TextLink>
          </li>
          <li>
            <SecLink href={ALL_GAPS} className={ALONE}>
              Known mistakes
            </SecLink>
          </li>
          <li>
            <SecLink href={REPOSITORY} className={ALONE}>
              The code on GitHub
            </SecLink>
          </li>
        </ul>
      </div>
    </footer>
  );
}
