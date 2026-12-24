"use client"; // Its papers come to the front, and open larger.

import { type ReactNode, useRef, useState } from "react";

import { CloseIcon, LargerIcon } from "@/components/icons";
import { iconButton } from "@/components/ui/button";
import { closeBack, openFrom } from "@/lib/motion";

export type Paper = {
  name: string;
  icon: ReactNode;
  title: string;
  /** How much of it there is. */
  count: string;
  /** The file or the address that it comes from. */
  file: string;
  /** What it is, in one line. */
  about: string;
  content: ReactNode;
};

/** The one that lies in front at first. */
const IN_FRONT = 2;

/**
 * Four papers that lie over each other. The one that is clicked, or that has the focus, comes to the front; each
 * can be opened larger. On a phone they lie side by side in a row that a finger moves.
 */
export function Desk({ papers }: { papers: Paper[] }) {
  const [front, setFront] = useState(papers[IN_FRONT]?.name);
  const [large, setLarge] = useState<Paper>();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const close = () => dialogRef.current && closeBack(dialogRef.current);

  return (
    <>
      <div className="desk" data-front={papers.findIndex(({ name }) => name === front)}>
        {papers.map((paper) => (
          <article
            key={paper.name}
            data-front={paper.name === front || undefined}
            onPointerDown={() => setFront(paper.name)}
            onFocus={() => setFront(paper.name)}
            className="paper"
          >
            <Head paper={paper}>
              <h3 className="text-base font-medium whitespace-nowrap">
                <button
                  type="button"
                  aria-current={paper.name === front || undefined}
                  className="paper-title"
                >
                  {paper.title}
                </button>
              </h3>
              <button
                type="button"
                aria-haspopup="dialog"
                title="Larger"
                onClick={() => {
                  setLarge(paper);
                  if (dialogRef.current) openFrom(dialogRef.current);
                }}
                className={iconButton("relative z-1 order-last -mr-2 shrink-0 noscript:hidden")}
              >
                <LargerIcon />
                <span className="sr-only">Open “{paper.title}” larger</span>
              </button>
            </Head>
            <About>{paper.about}</About>
            <div className="paper-content">{paper.content}</div>
          </article>
        ))}
      </div>
      <dialog
        ref={dialogRef}
        aria-label={large?.title}
        onClose={() => setLarge(undefined)}
        onCancel={(event) => {
          event.preventDefault();
          close();
        }}
        onClick={(event) => event.target === event.currentTarget && close()}
        className="paper-large shadow-float backdrop:bg-scrim"
      >
        {large && (
          <div className="flex max-h-[inherit] flex-col">
            <Head paper={large}>
              <h3 className="text-base font-medium whitespace-nowrap">{large.title}</h3>
              <button
                type="button"
                aria-label="Close"
                title="Close"
                onClick={close}
                className={iconButton("order-last -mr-2")}
              >
                <CloseIcon />
              </button>
            </Head>
            <About>{large.about}</About>
            {/* It scrolls, so the keyboard must reach it. */}
            <div tabIndex={0} className="paper-content overflow-y-auto overscroll-contain">
              {large.content}
            </div>
          </div>
        )}
      </dialog>
    </>
  );
}

function Head({ paper: { icon, count, file }, children }: { paper: Paper; children: ReactNode }) {
  return (
    <header className="flex h-14 shrink-0 items-center gap-2.5 px-4 [&>svg]:shrink-0 [&>svg]:text-ink-2">
      {icon}
      {children}
      <span className="rounded-control bg-well px-1.5 text-micro leading-5 whitespace-nowrap text-ink-2 tabular-nums">
        {count}
      </span>
      <span className="ml-auto min-w-0 truncate text-micro text-ink-3 max-sm:invisible">
        {file}
      </span>
    </header>
  );
}

function About({ children }: { children: ReactNode }) {
  return (
    <p className="mx-4 shrink-0 rounded-control bg-well px-3 py-2 text-caption text-ink-2">{children}</p>
  );
}
