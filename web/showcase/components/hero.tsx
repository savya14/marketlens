import type { Listed } from "@/components/company-picker";

import type { Entry } from "../lib/entry";
import { Explorer } from "./explorer";
import { Film } from "./film";
import { HeroStart } from "./hero-start";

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
    <section aria-labelledby="headline" className="hero">
      <Film />
      <div aria-hidden className="hero-soft" />
      <div className="hero-words px-(--gutter) text-center text-on-film-deep">
        <h1 id="headline" className="hero-headline font-display text-hero">
          {/* On a phone the lines break where they fit. */}
          See the filing <br className="max-sm:hidden" />
          behind every number.
        </h1>
        <div className="hero-command-place">
          <HeroStart />
        </div>
      </div>
      <Explorer companies={companies} first={first} />
      <div aria-hidden className="hero-fade" />
    </section>
  );
}
