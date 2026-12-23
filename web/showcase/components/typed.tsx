import { type CSSProperties, Fragment } from "react";

/**
 * A headline that types itself: each letter is there at once, one after the other (app/hero.css). It only delays
 * what is in the page, so it needs no script; a screen reader gets the sentence as one. On a phone the
 * lines break where they fit.
 */
export function Typed({ lines }: { lines: string[] }) {
  let at = 0;
  return (
    <>
      <span className="sr-only">{lines.join(" ")}</span>
      <span aria-hidden>
        {lines.map((line, row) => (
          <Fragment key={line}>
            {row > 0 && <br className="max-sm:hidden" />}
            {line.split(" ").map((word, index) => (
              <Fragment key={index}>
                {(row > 0 || index > 0) && " "}
                {/* A word does not break between its letters. */}
                <span className="inline-block whitespace-nowrap">
                  {[...word].map((letter, place) => (
                    <span key={place} className="typed" style={{ "--at": at++ } as CSSProperties}>
                      {letter}
                    </span>
                  ))}
                </span>
              </Fragment>
            ))}
          </Fragment>
        ))}
      </span>
    </>
  );
}
