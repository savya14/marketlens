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
import type { Listed } from "@/components/company-picker";
import { ReceiptBody } from "@/components/receipt-body";
import { shortLabel } from "@/lib/metrics";
import { nothingFound } from "@/components/nothing-found";
import { Swap } from "@/components/swap";
import { TextLink } from "@/components/text-link";
import { Button, iconButton } from "@/components/ui/button";
import { companyName } from "@/lib/company-names";
import { useEarlyText } from "@/lib/early-text";
import { loadFigures, useFigures } from "@/lib/figures";
import { formatCount, formatValue } from "@/lib/format";
import { useLeaving } from "@/lib/leaving";
import { SLIDE } from "@/lib/motion";
import { columnsOf, newestOf } from "@/lib/periods";
import { receiptOf } from "@/lib/receipt";
import { findCompanies } from "@/lib/search";
import { cn } from "@/lib/utils";

import { type Entry, type EntryData, entryOf, type EntrySection, rowOfLeaf } from "../lib/entry";
import { placeLens, playHere } from "../lib/intro";
import { FILES } from "../lib/site";
import { Reader } from "./reader";
import { panelOf, TabList } from "./tab-list";

type View = "figures" | "text";

/** What a visitor sees first in the second tab. */
const FIRST_SECTION = "1A";

/**
 * The window of the start page: all companies of this site, and of the open one its newest annual report, its figures
 * and the text of the sections. The table is plain at first; then the reader comes up behind the window, and its lens
 * glides to the newest revenue and opens the receipt (lib/intro.ts). A button lets them do that again. The page has the data of the first
 * company; that of another one is loaded when the pointer comes near it.
 */
export function Explorer({ companies, first }: { companies: Listed[]; first: Entry }) {
  /** How often the lens was sent on its way again, and whether it is on it. */
  const [run, setRun] = useState(0);
  const [again, setAgain] = useState(false);
  /** Whether the lens lies where the film left it. The first value that a visitor looks at takes it away. */
  const [landed, setLanded] = useState(true);
  const [ticker, setTicker] = useState(first.ticker);
  /** The company in the window: the chosen one, as soon as its data is here. */
  const [entry, setEntry] = useState(first);
  const [code, setCode] = useState(FIRST_SECTION);
  const [view, setView] = useState<View>("figures");
  const [treeOpen, setTreeOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  // The scripts of the page measure and play before the first paint, but not for a page change inside the site.
  useLayoutEffect(() => {
    const root = rootRef.current;
    const hero = root?.closest<HTMLElement>(".hero");
    if (hero && root?.dataset.measured === undefined) playHere(hero);
  }, []);

  useEffect(() => {
    if (!again) return;
    const stop = new AbortController();
    const end = () => setAgain(false);
    for (const sign of ["keydown", "pointerdown", "wheel"]) {
      window.addEventListener(sign, end, { signal: stop.signal, passive: true });
    }
    return () => stop.abort();
  }, [again]);

  // The place of the value that the lens lies on is new with every size, and with the font.
  useLayoutEffect(() => {
    const root = rootRef.current;
    if (root === null || !landed) return;
    const watcher = new ResizeObserver(() => placeLens(root));
    watcher.observe(root);
    placeLens(root);
    void document.fonts.ready.then(() => placeLens(root));
    return () => watcher.disconnect();
  }, [landed, run]);

  const state = useFigures(ticker === first.ticker ? [] : [ticker], FILES).get(ticker);
  if (ticker !== entry.ticker) {
    if (ticker === first.ticker) setEntry(first);
    else if (state?.figures) setEntry(entryOf(state.figures as unknown as EntryData));
  }
  const failed = ticker !== entry.ticker && state?.error !== undefined;
  const sections = entry.annual?.sections ?? [];
  const section = sections.find((each) => each.code === code) ?? sections[0];
  const revenue = first.metrics.find(({ metric }) => metric === "revenue");
  const marked = revenue && newestOf(revenue.values);

  function choose(next: string, to: View, item = code) {
    setTicker(next);
    setView(to);
    setCode(item);
    setLanded(false);
    setTreeOpen(false);
  }

  function replay() {
    setTicker(first.ticker);
    setView("figures");
    setLanded(true);
    setTreeOpen(false);
    setAgain(true);
    setRun(run + 1);
  }

  /** Another value is looked at: from here on the receipts of the page take over. */
  function onLook(event: { target: EventTarget }) {
    if (event.target instanceof Element && event.target.closest("[data-receipt]")) setLanded(false);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") setLanded(false);
  }

  const showsLens = landed && marked !== undefined && view === "figures" && entry === first;
  return (
    <div
      ref={rootRef}
      role="group"
      aria-label="A look into the app"
      data-again={again || undefined}
      suppressHydrationWarning
      onPointerOver={onLook}
      onFocus={onLook}
      onKeyDown={onKeyDown}
      className="explorer"
    >
      <Reader key={`reader ${run}`} />
      <div className="explorer-glass">
        <Tree
          companies={companies}
          first={first.ticker}
          wanted={ticker}
          entry={entry}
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
          {failed && (
            <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 text-sm">
              The data of {companyName(ticker)} could not be loaded.
              <Button onClick={() => loadFigures([ticker], FILES)}>Try again</Button>
            </div>
          )}
          <Swap
            name={[entry.ticker, view, view === "text" ? section?.code : ""].join(" ")}
            how="flat"
            className="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)] overflow-clip"
          >
            <div
              {...panelOf("explorer", "figures")}
              hidden={view !== "figures"}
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
          </Swap>
        </div>
      </div>
      {showsLens && (
        <div key={`lens ${run}`} className="contents">
          <div aria-hidden className="explorer-lens ground-paper">
            {/* The figure of the table, magnified: the same type, weight and digits. */}
            <span className="text-[1.5rem]/none tabular-nums">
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


/** The end of the window fades into the page. Only the keyboard moves a panel: what has the focus comes out of there. */
const PANEL = "h-full scroll-pt-14 scroll-pb-44 overflow-hidden";

const ROW =
  "relative flex h-(--row) w-full items-center gap-2 rounded-control px-2 text-left text-caption transition-colors hover:bg-ink/5 active:bg-ink/10";

/** The companies, and what there is of the open one. */
function Tree({
  companies,
  first,
  wanted,
  entry,
  view,
  section,
  open,
  onChoose,
}: {
  companies: Listed[];
  /** The company that the page tells its story with; it is at the top. */
  first: string;
  wanted: string;
  entry: Entry;
  view: View;
  section: EntrySection | undefined;
  /** On a phone it lies over the figures, and only when it is asked for. */
  open: boolean;
  onChoose: (ticker: string, view: View, code?: string) => void;
}) {
  const [text, setText] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  useEarlyText(inputRef, setText);
  const closing = useLeaving([entry], ({ ticker }) => ticker, SLIDE.duration);
  const nameOf = ({ ticker, name }: Listed) => companyName(ticker, name);
  const rank = ({ ticker }: Listed) => Number(ticker !== first);
  const all = [...companies].sort((a, b) => rank(a) - rank(b) || nameOf(a).localeCompare(nameOf(b)));
  const found = text.trim() === "" ? all : findCompanies(all, text).map(({ company }) => company);
  const at = found.findIndex(({ ticker }) => ticker === entry.ticker);
  const near = (ticker: string) => ticker !== first && void loadFigures([ticker], FILES);

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && found[0]) onChoose(found[0].ticker, "figures");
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
          placeholder={`Search ${companies.length} companies`}
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          className="h-8 w-full rounded-control border border-control bg-card pr-2 pl-8 text-caption text-ink placeholder:text-ink-3 pointer-coarse:h-11 pointer-coarse:text-base"
        />
      </div>
      <ul className="explorer-list noscript:hidden">
        {/* The mark of the open row. The rows have one height, so its place is known before they have moved. */}
        {at >= 0 && (
          <li
            aria-hidden
            className="explorer-mark"
            style={
              { "--at": at + 1 + rowOfLeaf(entry, view === "text" ? section?.code : undefined) } as CSSProperties
            }
          />
        )}
        {found.map((company) => {
          const { ticker } = company;
          const shown = ticker === entry.ticker ? entry : closing.find((each) => each.ticker === ticker);
          return (
            <li key={ticker}>
              <button
                type="button"
                aria-expanded={ticker === entry.ticker}
                aria-busy={(ticker === wanted && wanted !== entry.ticker) || undefined}
                onPointerEnter={() => near(ticker)}
                onFocus={() => near(ticker)}
                onClick={() => onChoose(ticker, "figures")}
                className={cn(ROW, "aria-busy:bg-film-soft", ticker === entry.ticker ? "text-ink" : "text-ink-2")}
              >
                <ChevronIcon
                  className={cn(
                    "size-3 text-ink-3 transition-transform duration-(--slide) ease-lens",
                    ticker !== entry.ticker && "-rotate-90",
                  )}
                />
                <span className="truncate font-medium text-ink">{nameOf(company)}</span>
                <span className="ml-auto text-micro text-ink-3">{ticker}</span>
              </button>
              <div className="explorer-leaves" data-open={ticker === entry.ticker || undefined}>
                <ul>
                  {shown && (
                    <Leaves
                      entry={shown}
                      current={ticker !== entry.ticker ? undefined : view === "figures" ? "figures" : section?.code}
                      onChoose={(to, code) => onChoose(ticker, to, code)}
                    />
                  )}
                </ul>
              </div>
            </li>
          );
        })}
        {found.length === 0 && (
          <li role="status" className="px-2 py-1.5 text-caption text-ink-2">
            {nothingFound(text, companies)}
          </li>
        )}
      </ul>
      <noscript>
        <ul className="px-4 py-2 text-caption">
          {all.map((company) => (
            <li key={company.ticker} className="py-1">
              <TextLink href={`/companies/${company.ticker}`}>{nameOf(company)}</TextLink>
            </li>
          ))}
        </ul>
      </noscript>
    </nav>
  );
}

/** What there is of one company: its figures, its annual report with the sections, a newer report, and its page. */
function Leaves({
  entry,
  current,
  onChoose,
}: {
  entry: Entry;
  current: string | undefined;
  onChoose: (view: View, code?: string) => void;
}) {
  return (
    <>
      <li>
        <button
          type="button"
          aria-current={current === "figures" || undefined}
          onClick={() => onChoose("figures")}
          className={cn(ROW, LEAF)}
        >
          <FiguresIcon className="size-3.5" />
          Financials
        </button>
      </li>
      {entry.annual && <ReportRow {...entry.annual} />}
      {entry.annual?.sections.map(({ code, number, name }) => (
        <li key={code}>
          <button
            type="button"
            aria-current={current === code || undefined}
            onClick={() => onChoose("text", code)}
            className={cn(ROW, LEAF, "pl-9")}
          >
            <span className="w-12 shrink-0">{number}</span>
            {/* The tree is narrow, and the longest name says enough without its end. */}
            <span className="truncate">{name.replace(" and analysis", "")}</span>
          </button>
        </li>
      ))}
      {entry.newer && <ReportRow {...entry.newer} />}
      <PageRow label="Company page" href={`/companies/${entry.ticker}`}>
        <CompaniesIcon className="size-3.5" />
      </PageRow>
    </>
  );
}

const LEAF =
  "pl-6 text-ink-2 aria-current:text-film";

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
function Figures({ entry: { ticker, name, metrics, annual, newer } }: { entry: Entry }) {
  const reports = new Set([annual?.href, newer?.href].flatMap((href) => href?.split("/").pop() ?? []));
  const columns = columnsOf(metrics.map(({ values }) => values));
  return (
    <>
      <FinancialsTable metrics={metrics} reports={reports} company={name} />
      <div className="explorer-charts">
        {metrics.slice(0, 3).map(({ metric, label, values }) => (
          <figure key={metric}>
            <figcaption className="mb-3 text-caption text-ink-2">{shortLabel(metric, label)}</figcaption>
            <PeriodChart
              label={label}
              company={{ ticker, name }}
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
      <h2 className="font-display text-heading">
        {section.number}: {section.name}
      </h2>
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
