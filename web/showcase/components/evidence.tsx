import { Day } from "@/components/day";
import type { Schemas } from "@/lib/api/client";
import { formatCount, formatDate, formatExact } from "@/lib/format";

import {
  EVIDENCE,
  FOUND,
  MEASURED_ON,
  OPENED,
  percent,
  SPEED,
  TESTS,
  TOTALS,
} from "../lib/measured";
import {
  CabinetDrawing,
  CalendarDrawing,
  DoorsDrawing,
  FIGURES_IN_SHEET,
  RunwayDrawing,
  SlabsDrawing,
  TESTS_IN_SLAB,
  TowerDrawing,
} from "./drawings/evidence";
import { ResultCard } from "./result-card";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";

type Card = { className?: string };

/** The figure that is pulled out of all the others is the `example`. */
function FiguresCard({ example, className }: Card & { example?: Schemas["MetricValue"] }) {
  return (
    <ResultCard
      className={className}
      drawing={
        <TowerDrawing
          figures={TOTALS.figures}
          words={example ? [example.source_concept, formatExact(example.value, "").trim()] : []}
        />
      }
      number={formatCount(TOTALS.figures)}
      unit="figures"
      label="Each with the filing it came from"
      link={{ href: EVIDENCE.state, text: "The state of the data" }}
    >
      From the XBRL data that {TOTALS.companies} companies filed with their reports. A sheet is{" "}
      {formatCount(FIGURES_IN_SHEET)} of them.
    </ResultCard>
  );
}

function AnnualCard({ className }: Card) {
  return (
    <ResultCard
      className={className}
      drawing={
        <CabinetDrawing
          columns={10}
          open={[[6, 3]]}
          facing="right"
          found={`Both found · ${FOUND.annual} of ${TOTALS.annual} reports`}
          missing={`In another document · ${TOTALS.annual - FOUND.annual} of ${TOTALS.annual}`}
        />
      }
      number={percent(FOUND.annual, TOTALS.annual)}
      label="Annual reports with both main sections"
      link={{ href: EVIDENCE.counted, text: "How it was counted" }}
    >
      Risk factors and management&apos;s discussion were found in {FOUND.annual} of {TOTALS.annual}. The
      others put the discussion in another document.
    </ResultCard>
  );
}

function SpeedCard({ className }: Card) {
  return (
    <ResultCard
      className={className}
      drawing={<RunwayDrawing value={SPEED.milliseconds} target={SPEED.target} />}
      number={`${SPEED.milliseconds} ms`}
      unit="or less"
      label="For 95 of 100 pages"
      link={{ href: EVIDENCE.load, text: "The load test" }}
    >
      At {SPEED.requests} requests a second, all on one MacBook Air M4 without a network in between. The
      target was {SPEED.target} ms.
    </ResultCard>
  );
}

/** The drawers of a hundred reports; two of them are empty. */
function QuarterlyCard({ className }: Card) {
  return (
    <ResultCard
      className={className}
      drawing={
        <CabinetDrawing
          columns={20}
          open={[
            [12, 2],
            [13, 2],
          ]}
          facing="left"
          found={`Found · ${formatCount(FOUND.quarterly)} of ${formatCount(TOTALS.quarterly)} reports`}
          missing={`Of one company · ${TOTALS.quarterly - FOUND.quarterly} of ${formatCount(TOTALS.quarterly)}`}
        />
      }
      number={percent(FOUND.quarterly, TOTALS.quarterly)}
      label="Quarterly reports with the discussion"
      link={{ href: EVIDENCE.counted, text: "How it was counted" }}
    >
      Management&apos;s discussion was found in {formatCount(FOUND.quarterly)} of{" "}
      {formatCount(TOTALS.quarterly)}. The others are all of one company.
    </ResultCard>
  );
}

function TestsCard({ className }: Card) {
  return (
    <ResultCard
      className={className}
      drawing={<SlabsDrawing tests={TESTS.python} />}
      number={formatCount(TESTS.python)}
      unit="tests"
      label="For the data and the API, all passed"
      link={{ href: EVIDENCE.tests, text: "The last runs" }}
    >
      A slab is {TESTS_IN_SLAB} of them. The pages have {TESTS.unit + TESTS.browser} more, {TESTS.browser} of them in a
      real browser.
    </ResultCard>
  );
}

/** The first five cards, on both pages. */
function Cards({ example }: { example?: Schemas["MetricValue"] }) {
  return (
    <>
      <FiguresCard example={example} className="evidence-wide" />
      <SpeedCard />
      <AnnualCard />
      <QuarterlyCard />
      <TestsCard />
    </>
  );
}

/** What the start page shows of the measurements, and the way to the others. */
export function Proof({ example }: { example?: Schemas["MetricValue"] }) {
  return (
    <Section id="proof">
      <SectionHead id="proof" lines={["Computed from filings,", "not typed by hand"]}>
        A program takes every figure from the data that companies file with their reports. How well it does that was
        counted and timed on <Day>{MEASURED_ON}</Day>, and each card links to the record.
      </SectionHead>
      <div className="evidence evidence-aside">
        <Cards example={example} />
      </div>
      <SquareLink href="/how-it-is-built" className="mt-7">
        See how it is built
      </SquareLink>
    </Section>
  );
}

/** What was measured, each number with a drawing that is made of it, its conditions and its source. */
export function Evidence({
  example,
  newest,
  refreshed,
}: {
  /** The figure that is pulled out of all the others. */
  example?: Schemas["MetricValue"];
  /** The newest filing in the data, and the day on which the SEC was last asked, if it was. */
  newest: string | null;
  refreshed?: string;
}) {
  // A build that did not ask the SEC has an empty text here.
  const day = refreshed || newest;
  return (
    <section id="measured" aria-labelledby="measured-title" className="mt-14">
      <h2 id="measured-title" className="font-display text-heading">
        Measured, not promised
      </h2>
      <p className="mt-2 max-w-text text-ink-2">
        Counted in the database and timed on the full app, on <Day>{MEASURED_ON}</Day> if a card names no other day. Each
        drawing is made of its number, and each card links to where that is written down.
      </p>
      <div className="evidence">
        <Cards example={example} />
        <ResultCard
          className="evidence-half"
          drawing={<DoorsDrawing pages={OPENED.pages} />}
          number={String(OPENED.answered)}
          unit={`of ${OPENED.pages}`}
          label="Pages answer after a fresh install"
          link={{ href: EVIDENCE.release, text: "The release check" }}
        >
          Every company, its financials and its newest report, in the trial release {OPENED.release}. A
          door for each.
        </ResultCard>
        {day && (
          <ResultCard
            className="evidence-half"
            drawing={<CalendarDrawing date={day} />}
            number={formatDate(day).replace(/,.*/, "")}
            label={refreshed ? "The last time this site asked the SEC" : "The newest filing in this data"}
            link={{ href: EVIDENCE.refresh, text: "The daily runs" }}
          >
            This site asks for new filings every day, and every page says how old its data is.
          </ResultCard>
        )}
      </div>
    </section>
  );
}
