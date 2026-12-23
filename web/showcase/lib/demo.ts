import type { Schemas } from "@/lib/api/client";
import { apiGet, getCompanies, getFiling, getFinancials } from "@/lib/api/server";
import { KEY_METRICS, type Tab } from "@/lib/company";
import { MAX_COMPARED } from "@/lib/compare";
import type { SectionHref } from "@/lib/filings";
import { formatDate } from "@/lib/format";

/**
 * What the pages of the showcase show. The database behind the API has only the demo companies in its
 * universe (scripts/showcase.py), so no list of them is needed here.
 */

export const REPOSITORY = "https://github.com/savya14/marketlens";
/** The host of the site. Next adds the folder: a shared link needs the full address of its picture. */
export const HOST = "https://savya14.github.io";

/** The API's largest window of text. */
const LARGEST_WINDOW = 100_000;

type Window = Schemas["SectionWindow"];
type Report = Schemas["FilingDetail"];

/** The reports of a company that have a page here: the newest one, and the newest annual one. */
export async function reportsOf(ticker: string): Promise<Report[]> {
  const newest = async (form?: "10-K") => {
    const { filings } = await apiGet("/v1/companies/{ticker}/filings", {
      path: { ticker },
      query: { form, limit: 1 },
    });
    return filings.map(({ accession_no }) => accession_no);
  };
  const accessions = new Set([...(await newest()), ...(await newest("10-K"))]);
  return Promise.all([...accessions].map(getFiling));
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

export function companyTabs(ticker: string): Tab[] {
  return [
    { href: `/companies/${ticker}`, label: "Overview", current: true },
    { href: "/compare", label: "Compare" },
  ];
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

/** The companies that are compared, and the key metrics with the names the API gives them. */
export async function comparisonChoices() {
  const tickers = (await getCompanies()).slice(0, MAX_COMPARED).map(({ ticker }) => ticker);
  const { metrics } = await getFinancials(tickers[0] ?? "", "annual");
  return { tickers, metrics: metrics.filter(({ metric }) => KEY_METRICS.includes(metric)) };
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
export function installCommand(release: string): string {
  if (!isTrial(release)) {
    return `curl -fsSL ${REPOSITORY}/releases/latest/download/install.sh | bash`;
  }
  const script = `${REPOSITORY}/releases/download/${release}/install.sh`;
  return `curl -fsSL ${script} | MARKETLENS_RELEASE=${release} bash`;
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
