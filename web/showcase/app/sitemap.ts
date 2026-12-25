import type { MetadataRoute } from "next";

import { getCompanies } from "@/lib/api/server";
import { KEY_METRICS } from "@/lib/company";
import { inSectors, sectorPage } from "@/lib/search";

import { allReports, financialsPath, sectionHref } from "../lib/demo";
import { comparisonLinks } from "../lib/comparison";
import { addressOf } from "../lib/site";

export const dynamic = "force-static";

/** Every page of the site. A test compares it with the finished files. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [companies, reports] = await Promise.all([getCompanies(), allReports()]);
  const paths = [
    "/",
    "/dashboard",
    "/companies",
    "/metrics",
    "/how-it-is-built",
    "/about",
    "/install",
    ...comparisonLinks(KEY_METRICS).map(({ href }) => href),
    ...inSectors(companies).flatMap(({ sector }) => (sector === null ? [] : [sectorPage(sector)])),
    ...companies.flatMap(({ ticker }) => [
      `/companies/${ticker}`,
      financialsPath(ticker, "annual"),
      financialsPath(ticker, "quarterly"),
    ]),
    ...reports.flatMap((report) => [
      `/filings/${report.accession_no}`,
      ...report.sections.slice(1).map((section) => sectionHref(report, section)),
    ]),
  ];
  return paths.map((path) => ({ url: addressOf(path) }));
}
