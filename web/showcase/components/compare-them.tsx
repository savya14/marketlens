import { ComparisonView } from "@/components/comparison-view";
import { Panel } from "@/components/ui/panel";
import type { Schemas } from "@/lib/api/client";
import type { CompanyRow } from "@/lib/company-rows";
import { sortCompanies } from "@/lib/search";

import { comparedAtFirst, comparisonLinks } from "../lib/comparison";
import { FILES } from "../lib/site";
import { FirstRows } from "./first-rows";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";

/** What the small chart offers; the dashboard has six. */
const METRICS = ["revenue", "net_income", "cash"];
const ROWS = 5;

/** The dashboard, small: the real chart and the first rows of the real table. */
export async function CompareThem({
  companies,
  rows,
  reports,
}: {
  companies: Pick<Schemas["CompanyItem"], "ticker" | "name" | "sector">[];
  rows: CompanyRow[];
  reports: string[];
}) {
  const { start, figures } = await comparedAtFirst(METRICS);
  const valueOf = (ticker: string, metric: string) =>
    rows.find((row) => row.ticker === ticker)?.values[metric]?.value;
  const largest = sortCompanies(rows, { by: "revenue", down: true }, valueOf).slice(0, ROWS);
  return (
    <Section id="dashboard">
      <SectionHead id="dashboard" lines={["Compare them all"]}>
        Put up to five companies in one chart, or sort all {companies.length} by any figure.
      </SectionHead>
      <div className="@container/main mt-7 space-y-4 sm:mt-10">
        <ComparisonView
          companies={companies}
          start={start}
          inPage={figures}
          metrics={comparisonLinks(METRICS)}
          files={FILES}
          address="none"
          reports={reports}
        />
        {/* The start page has no bar that stays, so the names of the columns stay at the very top. */}
        <Panel aria-label="The largest by revenue" className="overflow-clip [--below-bar:0px]">
          <p className="px-4 py-2.5 text-caption text-ink-2">
            Newest fiscal year, in billions of dollars
          </p>
          <FirstRows rows={largest} metrics={METRICS} reports={reports} />
        </Panel>
      </div>
      <SquareLink href="/dashboard" className="mt-7">
        Open the dashboard
      </SquareLink>
    </Section>
  );
}
