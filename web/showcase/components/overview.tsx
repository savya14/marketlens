import { DottedBars } from "@/components/dotted-bars";
import { DottedRing } from "@/components/dotted-ring";
import { FigureStrip } from "@/components/figure-strip";
import { ValueCell } from "@/components/financials-table";
import { LIST_ID } from "@/components/nav-links";
import { MoreLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import { ListRow, RowList } from "@/components/ui/row-list";
import type { Schemas } from "@/lib/api/client";
import { companyName } from "@/lib/company-names";
import { type CompanyRow, largestBy } from "@/lib/company-rows";
import { filingName, filingPeriod } from "@/lib/filings";
import { formatCount, formatDate, formatRounded } from "@/lib/format";
import { ALL_METRICS, labelOf } from "@/lib/metrics";
import { periodLabel } from "@/lib/periods";
import { inSectors } from "@/lib/search";

const BARS = 6;
const ROWS = 5;

/** What there is at a glance: counted, drawn, and the first rows of the two lists that go on elsewhere. */
export function Overview({
  rows,
  filings,
  values,
}: {
  rows: CompanyRow[];
  /** All reports of the site, the newest first. */
  filings: Schemas["FilingDetail"][];
  values: { all: number; derived: number };
}) {
  const reports = new Set(filings.map(({ accession_no }) => accession_no));
  const sectors = inSectors(rows).filter(({ sector }) => sector !== null).length;
  const annual = filings.filter(({ form_type }) => form_type === "10-K").length;
  const [day = "—", year] = filings[0] ? formatDate(filings[0].filing_date).split(", ") : [];
  return (
    <>
      <FigureStrip
        figures={[
          { name: "Companies", value: String(rows.length), of: `in ${sectors} sectors`, note: "Large US companies from the S&P 500" },
          { name: "Figures", value: formatCount(values.all), note: "Each one links to its SEC filing" },
          { name: "Metrics", value: String(ALL_METRICS.length), note: "From revenue to shares outstanding" },
          {
            name: "Reports",
            value: String(filings.length),
            note: `${annual} annual and ${filings.length - annual} quarterly, to read here`,
          },
          { name: "Newest report", value: day, of: year, note: "The day it was filed with the SEC" },
        ]}
      />
      <div className="grid gap-4 @4xl/main:grid-cols-2">
        <Panel aria-labelledby="largest-revenue" className="flex min-h-97 flex-col p-4">
          <h2 id="largest-revenue" className="text-lead font-medium">
            Largest by revenue
          </h2>
          <div className="my-auto pt-8 pb-4">
            <DottedBars
              label={labelOf("revenue")}
              bars={largestBy(rows, "revenue", BARS).map(({ row: { ticker, name }, value }) => ({
                ticker,
                name: companyName(ticker, name),
                value,
              }))}
              reports={reports}
            />
          </div>
        </Panel>
        <Panel aria-labelledby="obtained" className="flex min-h-97 flex-col p-4">
          <h2 id="obtained" className="text-lead font-medium">
            Where the figures come from
          </h2>
          <DottedRing
            unit="Figures"
            parts={[
              { name: "Reported by the company", short: "Reported", count: values.all - values.derived },
              { name: "Derived from two longer periods", short: "Derived", count: values.derived },
            ]}
          />
        </Panel>
      </div>
      <div className="grid gap-4 @4xl/main:grid-cols-2">
        <Panel aria-labelledby="largest-income" className="overflow-clip">
          <PanelHead id="largest-income" title="Largest net income">
            <MoreLink href={`#${LIST_ID}`}>View all</MoreLink>
          </PanelHead>
          <RowList>
            {largestBy(rows, "net_income", ROWS).map(({ row: { ticker, name }, value }, at) => (
              <ListRow
                key={ticker}
                tile={String(at + 1).padStart(2, "0")}
                ticker={ticker}
                title={companyName(ticker, name)}
                about={`${ticker} · ${periodLabel(value.fiscal_year, value.fiscal_period)}`}
                href={`/companies/${ticker}`}
              >
                <ValueCell
                  value={value}
                  label={labelOf("net_income")}
                  company={companyName(ticker, name)}
                  reports={reports}
                  className="font-medium text-ink"
                >
                  {formatRounded(value.value, value.unit)}
                </ValueCell>
              </ListRow>
            ))}
          </RowList>
        </Panel>
        <Panel aria-labelledby="newest-reports" className="overflow-clip">
          <PanelHead id="newest-reports" title="Newest reports" count={filings.length}>
            <MoreLink href="/companies">All companies</MoreLink>
          </PanelHead>
          <RowList>
            {filings.slice(0, ROWS).map((filing) => (
              <ListRow
                key={filing.accession_no}
                tile={filing.form_type}
                ticker={filing.ticker}
                title={companyName(filing.ticker, filing.company_name)}
                about={`${filing.ticker} · ${filingPeriod(filing)}`}
                href={`/filings/${filing.accession_no}`}
                name={filingName(filing)}
              >
                {formatDate(filing.filing_date)}
              </ListRow>
            ))}
          </RowList>
        </Panel>
      </div>
    </>
  );
}
