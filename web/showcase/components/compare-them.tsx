import { ComparisonView } from "@/components/comparison-view";
import type { Schemas } from "@/lib/api/client";

import { comparedAtFirst, comparisonLinks } from "../lib/comparison";
import { FILES } from "../lib/site";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";

/** What the small chart offers; the dashboard has six. */
const METRICS = ["revenue", "net_income", "cash"];

/** One chart of the dashboard. Everything that can be chosen there is there. */
export async function CompareThem({
  companies,
  reports,
}: {
  companies: Pick<Schemas["CompanyItem"], "ticker" | "name" | "sector">[];
  reports: string[];
}) {
  const { start, figures } = await comparedAtFirst(METRICS);
  return (
    <Section id="dashboard">
      <SectionHead id="dashboard" lines={["Compare them all"]}>
        Five companies here, all {companies.length} on the dashboard. Click any point to see the filing it came from.
      </SectionHead>
      <div className="@container/main mt-7 sm:mt-10">
        <ComparisonView
          companies={companies}
          start={start}
          inPage={figures}
          metrics={comparisonLinks(METRICS)}
          files={FILES}
          address="none"
          small
          reports={reports}
        />
      </div>
      <SquareLink href="/dashboard" className="mt-7">
        Open the dashboard
      </SquareLink>
    </Section>
  );
}
