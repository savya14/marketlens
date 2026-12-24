import type { Metadata } from "next";
import Link from "next/link";

import { CompanyTile } from "@/components/company-logo";
import { Sentence } from "@/components/company-header";
import { ComparisonView } from "@/components/comparison-view";
import { ArrowIcon } from "@/components/icons";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { SectorIcon } from "@/components/sector-icon";
import { MoreLink } from "@/components/text-link";
import { buttonStyle } from "@/components/ui/button";
import { Panel, PanelHead } from "@/components/ui/panel";
import { ListRow, RowList } from "@/components/ui/row-list";
import type { Schemas } from "@/lib/api/client";
import { getCompanies, getFinancials } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { companyName } from "@/lib/company-names";
import { largestBy } from "@/lib/company-rows";
import { MAX_COMPARED } from "@/lib/compare";
import { filingName, filingPeriod } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { labelOf } from "@/lib/metrics";
import { inSectors, sectorPage, sectorSlug } from "@/lib/search";
import { cn } from "@/lib/utils";

import { ReportMistake } from "../../../../components/report-mistake";
import { RowsFiles } from "../../../../components/rows-files";
import { ScrollFollower } from "../../../../components/scroll-follower";
import { SectorStage } from "../../../../components/sector-stage";
import { comparisonLinks, figuresAtFirst } from "../../../../lib/comparison";
import { reportsOf, rowsOf, sectionHref } from "../../../../lib/demo";
import { reportPath } from "../../../../lib/report";
import { halvesOf, leadersSentence, olderOf, PARTS, standsOf, yearsOf } from "../../../../lib/sector-page";
import { ABOUT_SECTORS, WHAT_THEY_DO } from "../../../../lib/sectors";
import { described, FILES } from "../../../../lib/site";

type Props = { params: Promise<{ sector: string }> };

const NEWEST = 4;

export const dynamicParams = false;

const known = async () => inSectors(await getCompanies()).flatMap(({ sector }) => sector ?? []);

export async function generateStaticParams() {
  return (await known()).map((sector) => ({ sector: sectorSlug(sector) }));
}

async function sectorOf({ params }: Props): Promise<string> {
  const { sector: slug } = await params;
  const sector = (await known()).find((each) => sectorSlug(each) === slug);
  if (sector === undefined) throw new Error(`No sector ${slug}`);
  return sector;
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const sector = await sectorOf(props);
  const members = (await getCompanies()).filter((company) => company.sector === sector);
  const names = members.map(({ ticker, name }) => companyName(ticker, name));
  return described({
    path: sectorPage(sector),
    title: `${sector}: revenue and financials, with SEC sources`,
    description: `${names.slice(0, 5).join(", ")}: what they do and what they reported, every number with its SEC filing.`,
  });
}

/** A sector: who is in it, how large they are beside each other, what they do, and how to read their figures. */
export default async function SectorPage(props: Props) {
  const sector = await sectorOf(props);
  const [rows, sectors] = await Promise.all([rowsOf(KEY_METRICS), known()]);
  const members = rows.filter((row) => row.sector === sector);
  const byRevenue = largestBy(members, "revenue", members.length).map(({ row }) => row);
  const ordered = [...byRevenue, ...members.filter((row) => !byRevenue.includes(row))];
  const [only] = ordered.length === 1 ? ordered : [];
  const reports = new Map(
    await Promise.all(ordered.map(async ({ ticker }) => [ticker, await reportsOf(ticker)] as const)),
  );
  const newest = [...reports.values()].flat().sort((a, b) => b.filing_date.localeCompare(a.filing_date));
  const here = newest.map(({ accession_no }) => accession_no);
  const compared = ordered.slice(0, MAX_COMPARED).map(({ ticker }) => ticker);
  const [figures, own] = await Promise.all([
    figuresAtFirst(compared, KEY_METRICS),
    only ? getFinancials(only.ticker, "annual") : undefined,
  ]);
  const stands = KEY_METRICS.map((metric) => ({
    metric,
    of: own
      ? yearsOf(own.metrics.find((each) => each.metric === metric)?.values ?? [])
      : standsOf(members, metric),
    older: olderOf(members, metric),
  })).filter(({ of }) => of.length > 0);
  const about = ABOUT_SECTORS[sector];
  const leaders = leadersSentence(members);
  const names = new Map(members.map(({ ticker, name }) => [ticker, companyName(ticker, name)]));
  return (
    <Page>
      <PageHead
        title={
          <span className="flex items-center gap-3">
            <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-panel border border-line bg-film-soft text-film [&>svg]:size-5">
              <SectorIcon sector={sector} />
            </span>
            {sector}
          </span>
        }
        actions={
          <RowsFiles rows={ordered} metrics={KEY_METRICS} report={reportPath(sector)} name={sectorSlug(sector)} />
        }
      >
        {about?.what}
      </PageHead>
      {leaders && (
        <p className="-mt-1 mb-6 max-w-4xl text-heading leading-snug text-pretty text-ink-2">
          <Sentence pieces={leaders.slice(0, 2)} label={labelOf("revenue")} reports={new Set(here)} />
          <Sentence pieces={leaders.slice(2)} label={labelOf("net_income")} reports={new Set(here)} />
        </p>
      )}
      <div className="space-y-6">
        <SectorStage key={sector} stands={stands} company={only && names.get(only.ticker)} reports={here} />

        <section aria-labelledby="what-they-do">
          <h2 id="what-they-do" className="text-lead font-medium">
            {only ? "What it does" : "What they do"}
          </h2>
          <ul className="mt-3 grid gap-4 @2xl/main:grid-cols-6">
            {ordered.map(({ ticker }, at) => (
              <CompanyCard
                key={ticker}
                ticker={ticker}
                name={names.get(ticker) ?? ticker}
                report={reports.get(ticker)?.find(({ form_type }) => form_type === "10-K")}
                className={cn(
                  // Rows of two on a tablet, with a whole row for the first of an odd number.
                  at === 0 && ordered.length % 2 === 1 ? "@2xl/main:col-span-6" : "@2xl/main:col-span-3",
                  !only && (at < halvesOf(ordered.length) ? "@5xl/main:col-span-3" : "@5xl/main:col-span-2"),
                )}
              />
            ))}
          </ul>
        </section>

        {!only && (
          <section aria-labelledby="over-the-years">
            <h2 id="over-the-years" className="mb-3 text-lead font-medium">
              Over the years
            </h2>
            <ComparisonView
              key={sector}
              companies={rows.map(({ ticker, name, sector: of }) => ({ ticker, name, sector: of }))}
              start={{ tickers: compared, metric: "revenue", period: "annual" }}
              inPage={figures}
              metrics={comparisonLinks(KEY_METRICS)}
              files={FILES}
              address="query"
              page="/compare"
              reports={here}
            />
          </section>
        )}

        <div className="grid gap-4 @4xl/main:grid-cols-2">
          {about && (
            <Panel aria-labelledby="reading" className="overflow-clip">
              <PanelHead id="reading" title="How to read these figures" />
              <dl className="border-t border-line">
                {about.reading.map(({ title, text }) => (
                  <div key={title} className="border-line px-4 py-4 not-first:border-t">
                    <dt className="text-sm font-medium">{title}</dt>
                    <dd className="mt-1 text-sm text-pretty text-ink-2">{text}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
          )}
          <Panel aria-labelledby="newest-reports" className="overflow-clip">
            <PanelHead id="newest-reports" title="Newest reports" />
            <RowList>
              {newest.slice(0, NEWEST).map((filing) => (
                <ListRow
                  key={filing.accession_no}
                  ticker={filing.ticker}
                  title={companyName(filing.ticker, filing.company_name)}
                  about={`${filing.form_type} · ${filing.ticker} · ${filingPeriod(filing)}`}
                  href={`/filings/${filing.accession_no}`}
                  name={filingName(filing)}
                >
                  {formatDate(filing.filing_date)}
                </ListRow>
              ))}
            </RowList>
          </Panel>
        </div>

        <nav aria-labelledby="other-sectors">
          <h2 id="other-sectors" className="text-lead font-medium">
            Other sectors
          </h2>
          <ul className="mt-3 flex flex-wrap gap-2">
            {sectors
              .filter((each) => each !== sector)
              .map((each) => (
                <li key={each}>
                  <Link href={sectorPage(each)} prefetch={false} className={buttonStyle({ variant: "soft" }, "gap-2 rounded-full")}>
                    <SectorIcon sector={each} className="text-ink-2" />
                    {each}
                  </Link>
                </li>
              ))}
          </ul>
        </nav>
      </div>
      <ReportMistake path={sectorPage(sector)} />
      <ScrollFollower key={sector} />
    </Page>
  );
}

/** What a company does, and the way to the parts of its newest annual report that say it in its own words. */
function CompanyCard({
  ticker,
  name,
  report,
  className,
}: {
  ticker: string;
  name: string;
  report?: Schemas["FilingDetail"];
  className?: string;
}) {
  const parts = PARTS.flatMap((part) => {
    const section = report?.sections.find(({ item_code }) => item_code === part.item);
    return report && section ? [{ ...part, href: sectionHref(report, section) }] : [];
  });
  return (
    <li className={cn("panel flex flex-col p-4", className)}>
      <h3 className="flex items-center gap-3 text-base font-medium">
        <CompanyTile ticker={ticker} name={name} className="size-9" />
        <Link href={`/companies/${ticker}`} prefetch={false} className="transition-colors hover:text-film">
          <span data-name={ticker}>{name}</span>
        </Link>
        <span className="ml-auto text-caption font-normal text-ink-3">{ticker}</span>
      </h3>
      <p className="mt-1.5 mb-4 text-sm text-pretty text-ink-2">{WHAT_THEY_DO[ticker]}</p>
      <div className="mt-auto border-t border-line pt-3">
        {parts.length > 0 && (
          <>
            <p className="text-micro text-ink-3">In its newest annual report</p>
            <ul className="mt-1 flex flex-wrap gap-x-4">
              {parts.map(({ item, name: part, href }) => (
                <li key={item}>
                  <Link
                    href={href}
                    prefetch={false}
                    aria-label={`${part}, ${name}`}
                    className="group inline-flex min-h-7 items-center gap-1 text-caption font-medium transition-colors hover:text-film pointer-coarse:min-h-11"
                  >
                    {part}
                    <ArrowIcon className="size-3 text-ink-3 transition-colors group-hover:text-film" />
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
        {parts.length === 0 && <MoreLink href={`/companies/${ticker}`}>Its figures</MoreLink>}
      </div>
    </li>
  );
}
