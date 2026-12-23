import Link from "next/link";
import { Fragment, type ReactNode } from "react";

import { OutIcon } from "@/components/icons";
import { buttonStyle } from "@/components/ui/button";
import { formatDate, formatExact, formatValue } from "@/lib/format";
import { packReceipt, type Receipt, type ReceiptSubject } from "@/lib/receipt";
import { cn } from "@/lib/utils";

/**
 * A value as a link to the filing it came from. It carries what its receipt needs, and `ReceiptLayer`
 * shows it; without JavaScript it is still the link, with every digit in its title.
 */
export function ValueLink({
  children,
  className,
  ...subject
}: ReceiptSubject & { children?: ReactNode; className?: string }) {
  const { value } = subject;
  const shown = formatValue(value.value, value.unit);
  const counted =
    value.count_date !== null && value.count_date !== value.period_end
      ? `, counted ${formatDate(value.count_date)}`
      : "";
  return (
    <a
      href={value.source_url}
      target="_blank"
      rel="noreferrer"
      title={formatExact(value.value, value.unit) + counted}
      data-receipt={packReceipt(subject)}
      className={cn(
        // The link itself is as large as the digits; what can be hit is larger.
        "relative whitespace-nowrap text-ink tabular-nums underline decoration-film/45 decoration-1 underline-offset-4 transition-colors after:absolute after:-inset-x-2 after:-inset-y-1 pointer-coarse:after:-inset-y-3",
        "hover:text-film hover:decoration-film data-twin:bg-film-soft data-open:under-lens",
        shown.startsWith("-") && "text-negative",
        className,
      )}
    >
      {children ?? shown}
    </a>
  );
}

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
  const { company, period } = receipt;
  const size = sheet ? "large" : "default";
  return (
    <>
      <div id={factsId}>
        <p className="px-0.5 text-caption text-ink-2">
          {receipt.title}
          {company && <span className="text-ink-3"> · {company}</span>}
        </p>
        <p className="mt-0.5 px-0.5 text-heading font-semibold tabular-nums wrap-anywhere">
          {receipt.exact}
        </p>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 rounded-panel bg-well px-3 py-2.5 text-caption">
          <dt className="text-ink-2">{period.name}</dt>
          <dd className="text-right tabular-nums">{period.text}</dd>
          <dt className="text-ink-2">Concept</dt>
          <dd className="text-right font-mono text-micro/5 wrap-anywhere">
            <Concept name={receipt.concept} />
          </dd>
          <dt className="text-ink-2">Filing</dt>
          <dd className="text-right font-mono text-micro/5">{receipt.accession}</dd>
        </dl>
        <ul className="mt-3 space-y-1.5 px-0.5 text-caption text-ink-2">
          {receipt.notes.map((note) => (
            <li key={note.kind}>
              <strong
                className={cn("font-semibold", note.kind === "reported" ? "text-ink" : "text-note")}
              >
                {note.word}
              </strong>
              {note.rest}
            </li>
          ))}
        </ul>
      </div>
      <div className={cn("mt-3.5 flex gap-2", sheet ? "flex-col" : "flex-wrap max-sm:*:grow")}>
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
