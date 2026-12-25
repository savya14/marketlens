import type { Schemas } from "@/lib/api/client";
import { apiGet, getCompanies, getElsewhere, getFiling, getFinancials } from "@/lib/api/server";
import { type CompanyRow, rowOf } from "@/lib/company-rows";
import { comparisonWith, newestValue, peersOf } from "@/lib/compare";
import { companyTabs, type Tab } from "@/lib/company";
import type { SectionHref } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { REPOSITORY } from "@/lib/links";

/**
 * What the pages of the showcase show. The database behind the API has only the companies that it was built with
 * (scripts/showcase.py), so no list of them is needed here.
 */

/** The API's largest window of text. */
const LARGEST_WINDOW = 100_000;

type Window = Schemas["SectionWindow"];
type Report = Schemas["FilingDetail"];
type Period = "annual" | "quarterly";

/** The reports of a company that have a page here: the newest annual and the newest quarterly one, newest first. */
export async function reportsOf(ticker: string): Promise<Report[]> {
  const newest = async (form: "10-K" | "10-Q") => {
    const { filings } = await apiGet("/v1/companies/{ticker}/filings", {
      path: { ticker },
      query: { form, limit: 1 },
    });
    return filings.map(({ accession_no }) => accession_no);
  };
  const accessions = (await Promise.all([newest("10-K"), newest("10-Q")])).flat();
  const reports = await Promise.all(accessions.map(getFiling));
  return reports.sort((a, b) => b.filing_date.localeCompare(a.filing_date));
}

export async function allReports(): Promise<Report[]> {
  const companies = await getCompanies();
  return (await Promise.all(companies.map(({ ticker }) => reportsOf(ticker)))).flat();
}

/**
 * The first section is at /filings/{accession}, the address that every link to a report has; the others
 * are below it, by their kind: an address that ends in "II.1A" would look like a file to a server.
 */
export const sectionHref: SectionHref = ({ accession_no, sections }, section) =>
  `/filings/${accession_no}${section === sections[0] ? "" : `/${section.section_kind}`}`;

/** A path for each period: a finished file cannot answer a question behind a "?". */
export const financialsPath = (ticker: string, period: Period): string =>
  `/companies/${ticker}/financials${period === "annual" ? "" : "/quarterly"}`;

/** The tabs of a company. Its comparison begins with the largest others of its sector. */
export async function tabsOf(ticker: string, current: "overview" | "financials"): Promise<Tab[]> {
  const companies = await getCompanies();
  const revenues = new Map(
    await Promise.all(
      companies.map(async (company) => {
        const { metrics } = await getFinancials(company.ticker, "annual");
        return [company.ticker, newestValue(metrics, "revenue")?.value] as const;
      }),
    ),
  );
  const peers = peersOf(ticker, companies, (peer) => revenues.get(peer));
  return companyTabs(ticker, current, comparisonWith(ticker, peers));
}

/** All of a section: a visitor's browser has no API to ask for more. */
export async function wholeSection(accession: string, item: string): Promise<[Window, ...Window[]]> {
  const windowAt = (offset: number) =>
    apiGet("/v1/filings/{accession}/sections/{item}", {
      path: { accession, item },
      query: { offset, length: LARGEST_WINDOW },
    });
  const windows: [Window, ...Window[]] = [await windowAt(0)];
  for (let next = windows[0].next_offset; next !== null; ) {
    const window = await windowAt(next);
    windows.push(window);
    next = window.next_offset;
  }
  return windows;
}

/** The companies that the SEC could not be asked about today, as scripts/showcase.py found them. */
export function notRefreshed(list = process.env.SHOWCASE_NOT_REFRESHED): string[] {
  return (list ?? "").split(",").filter(Boolean);
}

/** For a company that was not brought up to date: the day of its newest report. */
export async function staleSince(ticker: string): Promise<string | undefined> {
  return notRefreshed().includes(ticker) ? (await reportsOf(ticker))[0]?.filing_date : undefined;
}

/** Every company with the newest value of these metrics. */
export async function rowsOf(metrics: string[]): Promise<CompanyRow[]> {
  return Promise.all(
    (await getCompanies()).map(async (company) => {
      const { metrics: annual } = await getFinancials(company.ticker, "annual");
      return rowOf(company, annual, metrics, await staleSince(company.ticker));
    }),
  );
}

/** Everything about a company that the browser may need: its own file at /data/{ticker}.json. */
export async function dataOf(ticker: string) {
  const [company, annual, quarterly, reports, elsewhere] = await Promise.all([
    apiGet("/v1/companies/{ticker}", { path: { ticker } }),
    getFinancials(ticker, "annual"),
    getFinancials(ticker, "quarterly"),
    reportsOf(ticker),
    getElsewhere(ticker, "annual"),
  ]);
  const { latest_filings: _filings, fiscal_years: _years, ...profile } = company;
  void [_filings, _years]; // the file has the reports and the figures themselves
  return { company: profile, annual: annual.metrics, quarterly: quarterly.metrics, reports, elsewhere };
}

/** How many values this site shows, over all companies, and how many of them are the difference of longer periods. */
export async function countValues(): Promise<{ all: number; derived: number }> {
  const counts = await Promise.all(
    (await getCompanies()).map(async ({ ticker }) => {
      const [annual, quarterly] = await Promise.all([
        getFinancials(ticker, "annual"),
        getFinancials(ticker, "quarterly"),
      ]);
      const values = [...annual.metrics, ...quarterly.metrics].flatMap((metric) => metric.values);
      return { all: values.length, derived: values.filter(({ derivation }) => derivation !== "reported").length };
    }),
  );
  return counts.reduce((sum, { all, derived }) => ({ all: sum.all + all, derived: sum.derived + derived }), {
    all: 0,
    derived: 0,
  });
}

/** A setting of the build. Missing is an error: a page must not say that its data is of "undefined". */
export function setting(name: "SHOWCASE_RELEASE"): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set; build the showcase with \`make showcase\``);
  return value;
}

/**
 * What a visitor types to install the app. A trial release is never GitHub's latest one, so its command
 * names it; for a real release the short command is enough, and it stays right after the next one.
 */
export function installCommand(release: string, port?: number): string {
  const trial = isTrial(release);
  const script = `${REPOSITORY}/releases/${trial ? `download/${release}` : "latest/download"}/install.sh`;
  const settings = [trial && `MARKETLENS_RELEASE=${release} `, port && `MARKETLENS_PORT=${port} `];
  return `curl -fsSL ${script} | ${settings.filter(Boolean).join("")}bash`;
}

/** v0.2.0-rc.2 is a trial, v0.2.0 is not. */
export function isTrial(release: string): boolean {
  return release.includes("-");
}

/** How old the data is. `refreshed` is the day the SEC was asked, if it was. */
export function dataLine(newest: string | null, refreshed: string | undefined): string {
  const filings = newest === null ? "No filings yet" : `Filings up to ${formatDate(newest)}`;
  return refreshed
    ? `${filings}. Refreshed on ${formatDate(refreshed)}.`
    : `${filings}. Not refreshed since release ${setting("SHOWCASE_RELEASE")}.`;
}
