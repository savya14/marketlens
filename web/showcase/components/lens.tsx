import type { CSSProperties } from "react";

import { ValueLink } from "@/components/receipt";
import { TextLink } from "@/components/text-link";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { Place, Story } from "../lib/story";

/** The widest that a character of these lines is on average, in widths of the letter m. */
const CHARACTER = 0.505;
/** How much of the lens's width a line can take, in percent. */
const ROOM = 87;
/** A row of figures fills the lens; a sentence has several lines, so its size is given. */
const SENTENCE = 4.7;

/**
 * The film with the lens on it. What the lens shows is text from the filing and not part of the image. Three
 * radio buttons move it (app/showcase.css), so it works without JavaScript. The film lies under the lens:
 * see `.film` there.
 */
export function Lens({ story: { company, annual, places, reports } }: { story: Story }) {
  const pages = new Set(reports.map(({ accession_no }) => accession_no));
  return (
    <div className="lens-stage">
      <div className="relative">
        <div aria-hidden className="film" />
        {annual && places.length > 0 && (
          <div className="lens">
            <div className="lens-across">
              <figure className="lens-down lens-rim ground-paper overflow-hidden rounded-panel bg-bg">
                <div className="lens-roll relative h-46 font-serif sm:h-60 lg:h-56">
                  {places.map((place) => (
                    <Passage
                      key={place.name}
                      place={place}
                      company={company.ticker}
                      here={pages.has(annual.accession_no) ? place.href : undefined}
                    />
                  ))}
                </div>
                <figcaption className="relative border-t border-line bg-bg px-4 py-3 text-caption text-ink-2 sm:px-6">
                  Word for word from {company.name ?? company.ticker}, {annual.form_type} for fiscal{" "}
                  {annual.fiscal_year}, filed {formatDate(annual.filing_date)}
                </figcaption>
              </figure>
            </div>
          </div>
        )}
      </div>
      {places.length > 1 && (
        // Above the shadow of the lens.
        <fieldset className="relative mt-7 lg:mt-20">
          <legend className="sr-only">What the lens shows</legend>
          <div className="flex flex-wrap gap-2">
            {places.map(({ name, label }, at) => (
              <label
                key={name}
                className="flex h-9 cursor-pointer items-center rounded-control border border-control px-3 text-sm font-medium text-ink transition-colors hover:bg-band has-checked:border-ink has-checked:bg-ink has-checked:text-on-film has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-(--focus) pointer-coarse:h-11 pointer-coarse:px-4"
              >
                <input
                  type="radio"
                  name="lens"
                  value={name}
                  defaultChecked={at === 0}
                  className="sr-only"
                />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
      )}
    </div>
  );
}

function Passage({
  place: { name, passage, value, label, href },
  company,
  here,
}: {
  place: Place;
  company: string;
  here: string | undefined;
}) {
  const { before, line, after } = passage;
  const { start, figure, end } = line;
  const isRow = figure !== undefined;
  const length = (start + (figure ?? "") + end).length;
  const size = isRow ? ROOM / (length * CHARACTER) : SENTENCE;
  return (
    <div
      data-place={name}
      style={{ "--size": `${Math.min(size, 5.6).toFixed(2)}cqi` } as CSSProperties}
      className="lens-passage absolute inset-0 grid grid-rows-[minmax(0,1fr)_auto_minmax(0,1fr)] px-4 text-(length:--size) leading-[1.62] text-ink-3 sm:px-6"
    >
      <Around lines={before} isRow={isRow} className="justify-end" />
      <p className={cn("font-medium text-ink", isRow && "whitespace-nowrap")}>
        {start}
        {figure && value ? (
          <ValueLink
            label={label}
            value={value}
            company={company}
            here={here && href}
            className="lens-figure mx-[0.1em] font-semibold text-film no-underline tabular-nums hover:no-underline"
          >
            {figure}
          </ValueLink>
        ) : null}
        {end}
        {!isRow && (
          <>
            {" "}
            <TextLink href={href} className="font-sans text-sm font-medium whitespace-nowrap">
              Read it here
            </TextLink>
          </>
        )}
      </p>
      <Around lines={after} isRow={isRow} />
    </div>
  );
}

/** The lines above or below, cut off by the rim. They are in the reader too, so nothing is lost here. */
function Around({
  lines,
  isRow,
  className,
}: {
  lines: string[];
  isRow: boolean;
  className?: string;
}) {
  return (
    <div aria-hidden className={cn("flex flex-col overflow-hidden", className)}>
      {lines.map((line, at) => (
        <p key={at} className={cn("shrink-0", isRow && line.length < 80 && "whitespace-nowrap")}>
          {line}
        </p>
      ))}
    </div>
  );
}
