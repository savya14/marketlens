import type { Listed } from "@/components/company-picker";

import type { Entry } from "../lib/entry";
import { INTRO_SCRIPT, LENS_SCRIPT } from "../lib/intro";
import { Explorer } from "./explorer";
import { HeroSearch } from "./hero-search";
import { Typed } from "./typed";

/**
 * The first screen. The film is a layer that stands still while the words and the window move over it, and at the
 * lower end it goes over into the page (app/hero.css).
 */
export function Hero({
  companies,
  first,
}: {
  companies: Listed[];
  /** The company in the window at first. */
  first: Entry;
}) {
  return (
    // The two scripts write on this element and on the window before React knows them.
    <section aria-labelledby="headline" className="hero" suppressHydrationWarning>
      <script dangerouslySetInnerHTML={{ __html: INTRO_SCRIPT }} />
      <div aria-hidden className="hero-film" />
      <div className="hero-words px-(--gutter) text-center text-on-film-deep">
        <h1 id="headline" className="hero-headline font-display text-hero">
          <Typed lines={["See the filing", "behind every number."]} />
        </h1>
        <div className="mt-7 sm:mt-8">
          <HeroSearch companies={companies} />
        </div>
      </div>
      <Explorer companies={companies} first={first} />
      <script dangerouslySetInnerHTML={{ __html: LENS_SCRIPT }} />
      <div aria-hidden className="hero-fade" />
    </section>
  );
}
