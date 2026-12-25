import Link from "next/link";
import { Fragment } from "react";

import { CopyIconButton } from "@/components/copy-button";
import { ChevronIcon, OutIcon } from "@/components/icons";
import { buttonStyle } from "@/components/ui/button";
import { sentenceOf } from "@/lib/metrics";
import type { Receipt } from "@/lib/receipt";
import { cn } from "@/lib/utils";

/** The words of a receipt that nobody has to know, each in one sentence. */
const WORDS: [word: string, sentence: string][] = [
  ["Concept", "The name that the company gave this figure in its report, so that a computer can read it too."],
  ["XBRL", "The format of these names and figures. The SEC asks every company to use it."],
  ["Accession number", "The number that the SEC gives to each filing it receives."],
];

/** An XBRL concept. It is one long word, so it may break between the words in it and nowhere else. */
function Concept({ name }: { name: string }) {
  const words = name.split(/(?<=:)|(?=[A-Z][a-z])/);
  return words.map((word, at) => (
    <Fragment key={at}>
      {at > 0 && <wbr />}
      {word.endsWith(":") ? <span className="whitespace-nowrap">{word}</span> : word}
    </Fragment>
  ));
}

/** What a receipt says. `sheet` is the form for a finger, with larger buttons below each other. */
export function ReceiptBody({
  receipt,
  sheet = false,
  factsId,
}: {
  receipt: Receipt;
  sheet?: boolean;
  /** For the open receipt: the value that it belongs to is described by it. */
  factsId?: string;
}) {
  const { company, period, label } = receipt;
  const size = sheet ? "large" : "default";
  const sentence = sentenceOf(label);
  return (
    <>
      <div id={factsId}>
        <p className={cn("px-0.5 text-caption text-ink-2", sheet && "pr-10")}>
          {receipt.title}
          {company && <span> · {company}</span>}
        </p>
        <div className="mt-0.5 flex items-start justify-between gap-2">
          <p className="px-0.5 text-heading font-semibold tabular-nums wrap-anywhere">{receipt.exact}</p>
          <CopyIconButton
            text={receipt.plain}
            label="Copy the number"
            className="-my-1 shrink-0 text-ink-2 noscript:hidden"
          />
        </div>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 rounded-panel bg-well px-3 py-2.5 text-caption">
          <dt className="text-ink-2">{period.name}</dt>
          <dd className="text-right tabular-nums">
            {period.text.split(" to ").map((day, i) => (
              <Fragment key={day}>
                {i > 0 && " to "}
                <span className="whitespace-nowrap">{day}</span>
              </Fragment>
            ))}
          </dd>
          <dt className="text-ink-2">Concept</dt>
          <dd className="text-right wrap-anywhere">
            <Concept name={receipt.concept} />
          </dd>
          <dt className="text-ink-2">Accession number</dt>
          <dd className="text-right whitespace-nowrap tabular-nums">{receipt.accession}</dd>
        </dl>
        <ul className="mt-3 space-y-1.5 px-0.5 text-caption text-ink-2">
          {receipt.notes.map((note) => (
            <li key={note.kind}>
              <strong className={cn("font-semibold", note.kind === "reported" ? "text-ink" : "text-note")}>
                {note.word}
              </strong>
              {note.rest}
            </li>
          ))}
        </ul>
      </div>
      {/* Its words are not read out with the value: they are for who asks. */}
      <details className="unfolds group/what mt-1.5 px-0.5 text-caption">
        <summary className="flex min-h-6 w-fit cursor-pointer items-center gap-1 text-ink-2 transition-colors hover:text-ink active:text-film pointer-coarse:min-h-11">
          What is this?
          <ChevronIcon className="size-3.5 transition-transform group-open/what:rotate-180" />
        </summary>
        <dl className="space-y-1.5 pt-1 text-ink-2">
          {[...(sentence ? [[label, sentence] as const] : []), ...WORDS].map(([word, text]) => (
            <div key={word}>
              <dt className="inline font-semibold text-ink">{word}: </dt>
              <dd className="inline">{text}</dd>
            </div>
          ))}
        </dl>
      </details>
      <div className={cn("mt-3 flex gap-2", sheet ? "flex-col" : "flex-wrap max-sm:*:grow")}>
        <a
          href={receipt.url}
          target="_blank"
          rel="noreferrer"
          className={buttonStyle({ variant: "primary", size }, sheet ? undefined : "flex-1")}
        >
          Open the filing on sec.gov
          <OutIcon />
        </a>
        {receipt.here && (
          <Link href={receipt.here} prefetch={false} className={buttonStyle({ size })}>
            Read it here
          </Link>
        )}
      </div>
    </>
  );
}
