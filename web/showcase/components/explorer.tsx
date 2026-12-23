"use client"; // The visitor opens companies and sections in it.

import Link from "next/link";
import {
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { FinancialsTable } from "@/components/financials-table";
import {
  ArrowIcon,
  ChevronIcon,
  CompaniesIcon,
  FilingsIcon,
  FiguresIcon,
  ReplayIcon,
  SearchIcon,
  SidebarIcon,
} from "@/components/icons";
import { PeriodChart } from "@/components/period-chart";
import { ReceiptBody } from "@/components/receipt";
import { TextLink } from "@/components/text-link";
import { iconButton } from "@/components/ui/button";
import { useEarlyText } from "@/lib/early-text";
import { formatCount, formatValue } from "@/lib/format";
import { columnsOf, newestOf } from "@/lib/periods";
import { receiptOf } from "@/lib/receipt";
import { matchCompanies } from "@/lib/search";
import { cn } from "@/lib/utils";

import { type Entry, type EntrySection, receiptBy } from "../lib/explorer";
import { panelOf, TabList } from "./tab-list";

type View = "figures" | "text";

/** The size of the lens, as in app/hero.css. */
const LENS = { width: 140, height: 46 };
/** What a visitor sees first in the second tab. */
const FIRST_SECTION = "1A";

/**
 * The window of the start page: the companies of this site with their newest annual report, their figures and the
 * text of the sections. It opens with a short film of itself, once: a name is typed, the table fills, the lens
 * lands on a value and its receipt opens. That is only CSS over the last state (app/hero.css), so the page is
 * complete at every moment; the pointer or a key ends it.
 */
export function Explorer({ entries }: { entries: Entry[] }) {
  const [first] = entries;
  const [run, setRun] = useState(0);
  const [still, setStill] = useState(false);
  /** Whether the lens lies where the film left it. The first value that a visitor looks at takes it away. */
  const [landed, setLanded] = useState(true);
  const [ticker, setTicker] = useState(first?.ticker);
  const [code, setCode] = useState(FIRST_SECTION);
  const [view, setView] = useState<View>("figures");
  const [treeOpen, setTreeOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (still) return;
    const end = () => setStill(true);
    window.addEventListener("keydown", end, { once: true });
    return () => window.removeEventListener("keydown", end);
  }, [still]);

  // The place of the value that the lens lands on: known only here, and new with every size.
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (root === null || !landed) return;
    const watcher = new ResizeObserver(() => placeLens(root));
    watcher.observe(root);
    placeLens(root);
    return () => watcher.disconnect();
  }, [landed, run]);

  const entry = entries.find((each) => each.ticker === ticker) ?? first;
  if (first === undefined || entry === undefined) return null;
  const sections = entry.annual?.sections ?? [];
  const section = sections.find((each) => each.code === code) ?? sections[0];
  const revenue = first.metrics.find(({ metric }) => metric === "revenue");
  const marked = revenue && newestOf(revenue.values);

  function choose(next: Entry, to: View, item = code) {
    setTicker(next.ticker);
    setView(to);
    setCode(item);
    setLanded(false);
    setTreeOpen(false);
  }

  function replay() {
    if (first) setTicker(first.ticker);
    setView("figures");
    setLanded(true);
    setTreeOpen(false);
    setStill(false);
    setRun(run + 1);
  }

  /** Another value is looked at: from here on the receipts of the page take over. */
  function onLook(event: { target: EventTarget }) {
    if (event.target instanceof Element && event.target.closest("[data-receipt]")) setLanded(false);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") setLanded(false);
  }

  const showsLens = landed && marked !== undefined && view === "figures";
  return (
    <div
      ref={rootRef}
      role="group"
      aria-label="A look into the app"
      data-still={still || undefined}
      data-again={run > 0 || undefined}
      onPointerEnter={(event) => event.pointerType === "mouse" && setStill(true)}
      onPointerDown={() => setStill(true)}
      onPointerOver={onLook}
      onFocus={onLook}
      onKeyDown={onKeyDown}
      className="explorer"
    >
      <div className="explorer-glass">
        <Tree
          key={`tree ${run}`}
          entries={entries}
          chosen={entry}
          view={view}
          section={section}
          open={treeOpen}
          onChoose={choose}
        />
        {/* A layer of its own: on a phone the list lies over it, also over the fixed column of its table. */}
        <div className="isolate flex min-w-0 flex-col bg-card [--bg:var(--card)]">
          <div className="flex h-12 shrink-0 items-center gap-1 border-b border-line bg-band/70 px-2">
            <button
              type="button"
              aria-expanded={treeOpen}
              aria-controls="explorer-tree"
              onClick={() => {
                setTreeOpen(!treeOpen);
                setLanded(false); // The receipt would lie over the list.
              }}
              className={iconButton("size-9 lg:hidden noscript:hidden")}
            >
              <SidebarIcon />
              <span className="sr-only">Companies and sections</span>
            </button>
            <TabList<View>
              id="explorer"
              label={`What is shown of ${entry.name}`}
              chosen={view}
              onChoose={(next) => {
                setView(next);
                setLanded(false);
              }}
              tabs={[
                { name: "figures", content: <><FiguresIcon /> Financials</> },
                ...(section
                  ? [{ name: "text" as const, content: <><FilingsIcon /> {section.number}</> }]
                  : []),
              ]}
              className="flex h-full min-w-0 items-end gap-0.5"
              tabClassName="explorer-tab"
            />
            <span className="ml-auto truncate px-2 text-micro text-ink-2 max-sm:hidden">
              {entry.name}
            </span>
            <button
              type="button"
              onClick={replay}
              title="Play it again"
              className={iconButton("size-9 max-sm:ml-auto motion-reduce:hidden noscript:hidden")}
            >
              <ReplayIcon />
              <span className="sr-only">Play it again</span>
            </button>
          </div>
          <div
            {...panelOf("explorer", "figures")}
            hidden={view !== "figures"}
            key={`figures ${run}`}
            className={cn(PANEL, "px-4 pt-1 lg:px-6")}
          >
            {/* The table takes as much room for its names as in the app. */}
            <div className="@container/main">
              <Figures entry={entry} />
            </div>
          </div>
          {section && (
            <div
              {...panelOf("explorer", "text")}
              hidden={view !== "text"}
              className={cn(PANEL, "px-5 pt-6 lg:px-10")}
            >
              <Beginning entry={entry} section={section} />
            </div>
          )}
        </div>
      </div>
      {showsLens && (
        <div key={`lens ${run}`} className="contents">
          <div aria-hidden className="explorer-lens ground-paper">
            <span className="font-serif text-[1.5rem]/none font-semibold tabular-nums">
              {formatValue(marked.value, marked.unit)}
            </span>
          </div>
          <div role="group" aria-label="The receipt of this number" className="explorer-receipt">
            <ReceiptBody
              receipt={receiptOf({
                label: revenue?.label ?? "",
                value: marked,
                company: first.name,
                here: first.annual?.href,
              })}
            />
          </div>
        </div>
      )}
    </div>
  );
}

/** Tells the stylesheet where the lens lands, and where there is room for the receipt. */
function placeLens(root: HTMLElement) {
  const link = root.querySelector("tbody [data-receipt]");
  if (link === null) return;
  const [value, frame, panel] = [link, root, link.closest("[role=tabpanel]") ?? root].map((each) =>
    each.getBoundingClientRect(),
  ) as [DOMRect, DOMRect, DOMRect];
  if (value.width === 0) return; // The other tab is open.
  const x = value.left + value.width / 2 - frame.left - LENS.width / 2;
  const y = value.top + value.height / 2 - frame.top - LENS.height / 2;
  const receipt = receiptBy({ x, y, ...LENS }, { width: frame.width, top: panel.top - frame.top });
  const set = (name: string, at: number) => root.style.setProperty(name, `${Math.round(at)}px`);
  set("--lens-x", x);
  set("--lens-y", y);
  set("--receipt-x", receipt.x);
  set("--receipt-y", receipt.y);
  root.style.setProperty("--lens-clip", "none");
  root.dataset.measured = "";
}

/** The end of the window fades into the page. Only the keyboard moves a panel: what has the focus comes out of there. */
const PANEL = "min-h-0 flex-1 scroll-pt-14 scroll-pb-44 overflow-hidden";

const ROW =
  "relative flex h-7 w-full items-center gap-2 rounded-control px-2 text-left text-caption transition-colors hover:bg-ink/5 pointer-coarse:h-11";

/** The companies, and what there is of the chosen one. */
function Tree({
  entries,
  chosen,
  view,
  section,
  open,
  onChoose,
}: {
  entries: Entry[];
  chosen: Entry;
  view: View;
  section: EntrySection | undefined;
  /** On a phone it lies over the figures, and only when it is asked for. */
  open: boolean;
  onChoose: (entry: Entry, view: View, code?: string) => void;
}) {
  const [text, setText] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  useEarlyText(inputRef, setText);
  const found = matchCompanies(entries, text);
  const at = found.indexOf(chosen);

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && found[0]) onChoose(found[0], "figures");
  }

  return (
    <nav
      id="explorer-tree"
      aria-label="Companies and sections"
      className={cn("explorer-tree", !open && "max-lg:hidden")}
    >
      <div className="relative m-2.5 noscript:hidden">
        <SearchIcon className="absolute top-1/2 left-2.5 z-10 size-3.5 -translate-y-1/2 text-ink-3" />
        <input
          ref={inputRef}
          type="search"
          aria-label="Find a company in this window"
          placeholder="Find a company"
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          className="h-8 w-full rounded-control border border-control bg-card pr-2 pl-8 text-caption text-ink placeholder:text-ink-3 pointer-coarse:h-11 pointer-coarse:text-base"
        />
        <span aria-hidden className="explorer-typing">
          {[...(entries[0]?.name.split(" ")[0] ?? "")].map((letter, index) => (
            <span key={index} style={{ "--at": index } as CSSProperties}>
              {letter}
            </span>
          ))}
        </span>
      </div>
      <ul
        style={{ "--rows": rowsOf(entries[0]) } as CSSProperties}
        className="px-2.5 pb-3 noscript:hidden"
      >
        {found.map((entry, index) => (
          <li
            key={entry.ticker}
            className={cn(entry !== chosen && "explorer-other", index > at && at >= 0 && "explorer-later")}
          >
            <button
              type="button"
              aria-expanded={entry === chosen}
              onClick={() => onChoose(entry, "figures")}
              className={cn(ROW, entry === chosen ? "text-ink" : "text-ink-2")}
            >
              <ChevronIcon className={cn("size-3 text-ink-3", entry !== chosen && "-rotate-90")} />
              <span className="font-semibold text-ink">{entry.ticker}</span>
              <span className="truncate">{entry.name}</span>
            </button>
            {entry === chosen && (
              <ul className="explorer-branch">
                <li>
                  <button
                    type="button"
                    aria-current={view === "figures" || undefined}
                    onClick={() => onChoose(entry, "figures")}
                    className={cn(ROW, LEAF)}
                  >
                    <FiguresIcon className="size-3.5" />
                    Financials
                  </button>
                </li>
                {entry.annual && <ReportRow {...entry.annual} />}
                {entry.annual?.sections.map((each) => (
                  <li key={each.code}>
                    <button
                      type="button"
                      aria-current={(view === "text" && each === section) || undefined}
                      onClick={() => onChoose(entry, "text", each.code)}
                      className={cn(ROW, LEAF, "pl-9")}
                    >
                      <span className="w-12 shrink-0">{each.number}</span>
                      <span className="truncate">{each.name}</span>
                    </button>
                  </li>
                ))}
                {entry.newer && <ReportRow {...entry.newer} />}
                <PageRow label="Company page" href={`/companies/${entry.ticker}`}>
                  <CompaniesIcon className="size-3.5" />
                </PageRow>
              </ul>
            )}
          </li>
        ))}
        {found.length === 0 && (
          <li className="px-2 py-1.5 text-caption text-ink-2">
            Not on this site. The full app has 50 companies.
          </li>
        )}
      </ul>
      <noscript>
        <ul className="px-4 py-2 text-caption">
          {entries.map(({ ticker, name }) => (
            <li key={ticker} className="py-1">
              <TextLink href={`/companies/${ticker}`}>{name}</TextLink>
            </li>
          ))}
        </ul>
      </noscript>
    </nav>
  );
}

/** How many rows the branch of a company has. */
function rowsOf(entry: Entry | undefined): number {
  const report = entry?.annual ? 1 + entry.annual.sections.length : 0;
  return 2 + report + (entry?.newer ? 1 : 0);
}

const LEAF =
  "pl-6 text-ink-2 aria-current:bg-film-soft aria-current:font-medium aria-current:text-film";

/** What has a page of its own is a link; everything else opens in the window. */
function PageRow({ label, href, children }: { label: string; href: string; children: ReactNode }) {
  return (
    <li>
      <Link href={href} prefetch={false} className={cn(ROW, LEAF, "group/page")}>
        {children}
        {label}
        <ArrowIcon className="ml-auto size-3 text-ink-3 transition-transform group-hover/page:translate-x-0.5" />
      </Link>
    </li>
  );
}

function ReportRow(report: { label: string; href: string }) {
  return (
    <PageRow {...report}>
      <FilingsIcon className="size-3.5" />
    </PageRow>
  );
}

/** The key figures of a company, and the first of them as small charts. */
function Figures({ entry: { metrics, annual, newer } }: { entry: Entry }) {
  const reports = new Set([annual?.href, newer?.href].flatMap((href) => href?.split("/").pop() ?? []));
  const columns = columnsOf(metrics.map(({ values }) => values));
  return (
    <>
      <FinancialsTable metrics={metrics} reports={reports} />
      <div className="explorer-charts">
        {metrics.slice(0, 3).map(({ metric, label, values }) => (
          <figure key={metric}>
            <figcaption className="mb-3 text-caption text-ink-2">{label}</figcaption>
            <PeriodChart
              label={label}
              values={values}
              columns={columns}
              reports={reports}
              className="h-24"
            />
          </figure>
        ))}
      </div>
    </>
  );
}

/** How a section begins, in the words of the filing. */
function Beginning({ entry, section }: { entry: Entry; section: EntrySection }) {
  return (
    <div className="mx-auto max-w-reading">
      <h3 className="font-display text-heading">
        {section.number}: {section.name}
      </h3>
      <p className="mt-1 text-caption text-ink-2">
        {entry.name}, {entry.annual?.label}. {formatCount(section.characters)} characters.{" "}
        <TextLink href={section.href}>Read all of it</TextLink>
      </p>
      <div className="mt-5 space-y-3 font-serif text-[1.0625rem]/[1.65]">
        {section.lines.map((line, at) => (
          <p key={at}>{line}</p>
        ))}
      </div>
    </div>
  );
}
