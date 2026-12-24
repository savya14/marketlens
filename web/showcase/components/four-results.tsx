import { MARK } from "@/components/mark";
import { companyName } from "@/lib/company-names";
import { formatCount } from "@/lib/format";

import { EVIDENCE, SECTORS, TOTALS } from "../lib/measured";
import {
  CompaniesDrawing,
  MetricsDrawing,
  REPORTS_IN_SHEET,
  ReportsDrawing,
  SectionsDrawing,
} from "./drawings/four";
import { ResultCard } from "./result-card";

/** What is in it: four numbers, held together by the lens. It fills one window on a large screen. */
export function FourResults({
  companies,
  company,
  section,
}: {
  /** The companies of this site: their blocks are blue. */
  companies: { sector: string | null }[];
  /** Whose reports the second card opens, and the section that the third one opens. */
  company: { ticker: string; name: string | null };
  section?: string;
}) {
  const sectors = SECTORS.map(([name, count]) => ({
    name,
    companies: count,
    here: companies.filter(({ sector }) => sector === name).length,
  }));
  return (
    <section id="what" aria-labelledby="what-title" className="border-t border-line">
      <h2 id="what-title" className="sr-only">
        What is in it
      </h2>
      <div className="four">
        <ResultCard
          drawing={<CompaniesDrawing sectors={sectors} />}
          number={formatCount(TOTALS.companies)}
          unit="companies"
          label={`In ${SECTORS.length} sectors`}
          link={{ href: "/companies", text: `See all ${companies.length}` }}
        >
          One block for each, one row for each sector. All of them are on this site.
        </ResultCard>
        <ResultCard
          drawing={<ReportsDrawing />}
          number={formatCount(TOTALS.reports)}
          unit="reports"
          label="Every 10-K and 10-Q since 2019"
          link={{
            href: `/companies/${company.ticker}`,
            text: `See those of ${companyName(company.ticker, company.name)}`,
          }}
        >
          {formatCount(TOTALS.annual)} annual ones, in blue, and {formatCount(TOTALS.quarterly)}{" "}
          quarterly ones. A sheet is {REPORTS_IN_SHEET} reports.
        </ResultCard>
        <ResultCard
          drawing={<SectionsDrawing />}
          number={formatCount(TOTALS.sections)}
          unit="sections"
          label="Of text, cut out of the reports"
          link={section ? { href: section, text: "Read one" } : { href: EVIDENCE.state, text: "How they were counted" }}
        >
          A column for each kind, as high as there are many. The blue one is the risk factors of the
          annual reports.
        </ResultCard>
        <ResultCard
          drawing={<MetricsDrawing companies={TOTALS.companies} />}
          number={formatCount(TOTALS.metrics)}
          unit="metrics"
          label="From revenue to shares outstanding"
          link={{ href: "/metrics", text: `See all ${TOTALS.metrics}` }}
        >
          A column for each, as high as the number of companies that have it. All {TOTALS.companies}{" "}
          have the six blue ones.
        </ResultCard>
        <Middle />
      </div>
    </section>
  );
}

/** The mark, large. A strip of film goes from each of its four pieces to a card, with a bracket that holds it. */
function Middle() {
  const ends = [
    { side: "left", x: "1.5%", y: "25%" },
    { side: "right", x: "98.5%", y: "25%" },
    { side: "left", x: "1.5%", y: "75%" },
    { side: "right", x: "98.5%", y: "75%" },
  ];
  return (
    <div aria-hidden data-enters className="four-middle">
      {/* What is cut off is never observed as visible, so the part that opens is inside. */}
      <div className="four-figure">
        <svg className="four-strips">
          {ends.map(({ x, y }) => (
            <g key={x + y}>
              <line x1={x} y1={y} x2="50%" y2="50%" />
              {/* The frames on the film; they travel to the lens. */}
              <line x1={x} y1={y} x2="50%" y2="50%" className="four-frames" />
            </g>
          ))}
        </svg>
        {ends.map(({ side, x, y }) => (
          <span key={x + y} className="four-bracket" data-side={side} style={{ top: y }} />
        ))}
        <svg viewBox="0 0 94 94" className="four-mark">
          <path d={MARK.pages} />
          <path d={MARK.lens} />
        </svg>
      </div>
    </div>
  );
}
