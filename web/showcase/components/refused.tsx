"use client"; // The list goes on by itself, and waits for a reader.

import { useState } from "react";

import { Day } from "@/components/day";
import { PauseIcon, PlayIcon } from "@/components/icons";
import { SecLink } from "@/components/text-link";
import { iconButton } from "@/components/ui/button";
import { formatDate } from "@/lib/format";
import { REPOSITORY } from "@/lib/links";

import { MEASURED_ON, TOTALS } from "../lib/measured";
import { type Case, type CaseRow, REFUSED } from "../lib/refused";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";
import { panelOf, TabList } from "./tab-list";

/**
 * What the checks stop: a list beside a ruler, and the sum that did not work out. The mark at the open entry fills
 * up, and its end opens the next one: there is no timer, so whatever stops the animation stops the list
 * (sections.css).
 */
export function Refused() {
  const [open, setOpen] = useState(REFUSED[0]?.id ?? "");
  const [playing, setPlaying] = useState(true);
  /** How often somebody has chosen an entry; it then stays a little longer, and its mark begins afresh. */
  const [chosen, setChosen] = useState(0);
  const [byHand, setByHand] = useState(false);
  const at = REFUSED.findIndex(({ id }) => id === open);

  return (
    <Section id="refused" onBand>
      <div data-enters data-playing={playing || undefined} className="refused">
        <div>
          <SectionHead id="refused" lines={["What we", "refuse to show"]}>
            When a number does not fit, you see a dash and not a guess. In the data on{" "}
            <Day>{MEASURED_ON}</Day>, our rules left out {TOTALS.leftOut} values, for one of four reasons.
          </SectionHead>
          <TabList
            id="refused"
            label="Reasons to leave out a value"
            upright
            tabs={REFUSED.map(({ id, count, title, where }) => ({
              name: id,
              content: (
                <>
                  <span aria-hidden className="refused-ruler">
                    <span className="refused-mark" data-by-hand={byHand || undefined}>
                      {id === open && (
                        <span
                          key={chosen}
                          className="refused-fill"
                          onAnimationEnd={() => {
                            setOpen(REFUSED[(at + 1) % REFUSED.length]?.id ?? open);
                            setByHand(false);
                          }}
                        />
                      )}
                    </span>
                  </span>
                  <span className="refused-words">
                    <span className="block text-base/snug font-medium">{title}</span>
                    <span className="refused-count">
                      {count} values · {where.split(" · ")[0]}
                    </span>
                  </span>
                </>
              ),
            }))}
            chosen={open}
            onChoose={(name) => {
              setOpen(name);
              setByHand(true);
              setChosen(chosen + 1);
            }}
            className="refused-tabs noscript:hidden"
            tabClassName="refused-tab"
          />
          <div className="mt-8 flex items-center gap-2">
            <SquareLink href={`${REPOSITORY}/blob/main/docs/specs/xbrl-facts.md`}>Read the rules</SquareLink>
            <button
              type="button"
              title={playing ? "Pause" : "Play"}
              onClick={() => setPlaying(!playing)}
              className={iconButton("motion-reduce:hidden noscript:hidden")}
            >
              {playing ? <PauseIcon /> : <PlayIcon />}
              <span className="sr-only">
                {playing ? "Pause the list" : "Let the list go on by itself"}
              </span>
            </button>
          </div>
        </div>
        <div className="refused-windows">
          {REFUSED.map((each) => (
            <Window key={each.id} of={each} open={each.id === open} />
          ))}
        </div>
      </div>
    </Section>
  );
}

/** The sum in a window: what was filed, what came out, and what the page shows. */
function Window({ of: { id, title, where, why, unit, rows, refused }, open }: { of: Case; open: boolean }) {
  const [company, value] = where.split(" · ");
  return (
    <div {...panelOf("refused", id)} className="refused-window" data-open={open || undefined}>
      <p className="refused-path text-caption text-ink-3">
        {company} / <span className="text-ink">{value}</span>
      </p>
      <div>
        <h3 className="text-lead font-medium text-ink">{title}</h3>
        <p className="mt-1 text-caption text-note">
          Not shown <span className="text-ink-3">/ {unit}</span>
        </p>
        <p className="mt-2.5 max-w-[56ch] text-pretty text-ink-2">{why}</p>
      </div>
      <table>
        <caption className="sr-only">
          {where}, {unit}
        </caption>
        <tbody>
          {rows.map((row) => (
            <Line key={row.label} row={row}>
              {row.value}
            </Line>
          ))}
          <Line row={refused} className="refused-value">
            <s>{refused.value}</s>
          </Line>
        </tbody>
        <tfoot>
          <Line row={{ label: "What you see here" }} className="font-medium">
            —
          </Line>
        </tfoot>
      </table>
    </div>
  );
}

function Line({
  row: { label, from },
  children,
  className,
}: {
  row: Pick<CaseRow, "label" | "from">;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <tr className={className}>
      <td>{children}</td>
      <th scope="row">
        <span className="mr-3">{label}</span>
        {from && (
          <span className="inline-block text-caption">
            <SecLink href={from.href}>
              {from.form}, {formatDate(from.filed)}
            </SecLink>
          </span>
        )}
      </th>
    </tr>
  );
}
