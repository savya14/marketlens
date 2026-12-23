"use client"; // The list goes on by itself until someone takes over.

import { useState } from "react";

import { PauseIcon, PlayIcon } from "@/components/icons";
import { SecLink } from "@/components/text-link";
import { iconButton } from "@/components/ui/button";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ALL_GAPS, type Gap, GAPS, GAPS_ON, isNear } from "../lib/gaps";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";
import { panelOf, TabList } from "./tab-list";

/**
 * What is wrong, as openly as what works, with the evidence. The bar beside the open entry fills in five seconds,
 * and its end opens the next one: there is no timer, so whatever stops the animation stops the list (sections.css).
 */
export function Wrong() {
  const [open, setOpen] = useState(GAPS[0]?.id ?? "");
  const [playing, setPlaying] = useState(true);
  const at = GAPS.findIndex(({ id }) => id === open);
  const gap = GAPS[at];

  return (
    <Section id="gaps" onBand>
      <div data-enters data-playing={playing || undefined} className="wrong">
        <div>
          <SectionHead id="gaps" lines={["What it", "gets wrong"]}>
            Mistakes that are in the data on {formatDate(GAPS_ON)}. Each stays here until it is
            corrected. <SecLink href={ALL_GAPS}>The full list</SecLink> is longer.
          </SectionHead>
          <TabList
            id="gap"
            label="Known mistakes"
            upright
            tabs={GAPS.map(({ id, title, where }) => ({
              name: id,
              content: (
                <>
                  <span aria-hidden className="wrong-ruler">
                    {id === open && (
                      <span
                        className="wrong-bar"
                        onAnimationEnd={() => setOpen(GAPS[(at + 1) % GAPS.length]?.id ?? open)}
                      />
                    )}
                  </span>
                  <span className="wrong-words">
                    <span className="block text-base font-medium">{title}</span>
                    <span className="block font-mono text-micro text-ink-3">{where}</span>
                  </span>
                </>
              ),
            }))}
            chosen={open}
            onChoose={(name) => {
              setOpen(name);
              setPlaying(false);
            }}
            className="wrong-tabs noscript:hidden"
            tabClassName="wrong-tab"
          />
          <div className="mt-8 flex items-center gap-2">
            {gap && <SquareLink href={gap.source.href}>{gap.source.text}</SquareLink>}
            <button
              type="button"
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
        <div className="wrong-panels">
          {GAPS.map((each) => (
            <Evidence key={each.id} gap={each} open={each.id === open} />
          ))}
        </div>
      </div>
    </Section>
  );
}

/** A window with the lines that show it; the wrong one is marked. */
function Evidence({ gap: { id, title, why, evidence }, open }: { gap: Gap; open: boolean }) {
  const { path, kind, lines } = evidence;
  return (
    <div {...panelOf("gap", id)} className="wrong-window" data-open={open || undefined}>
      <p className="flex h-11 items-center border-b border-line px-5 font-mono text-micro text-ink-3">
        {path[0]}
        <span className="text-ink">{path[1]}</span>
      </p>
      <div className="wrong-text border-b border-line py-4 pl-5">
        <h3 className="text-base font-medium">{title}</h3>
        <p className="mt-1 max-w-[34rem] text-caption text-pretty text-ink-2">{why}</p>
      </div>
      <ol className={cn("py-3", kind === "filing" ? "font-serif text-base" : "font-mono text-caption")}>
        {lines.map(({ mark, text, wrong }, at) => (
          <li
            key={at}
            className={cn(
              "wrong-line",
              wrong && "wrong-line-marked",
              !isNear(lines, at) && "max-sm:hidden",
            )}
          >
            <span className="wrong-mark">{mark}</span>
            <span className="wrong-text">
              {text}
              {wrong && (
                <strong className={cn("font-sans text-caption font-medium text-note", text && "ml-3")}>
                  {wrong}
                </strong>
              )}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
