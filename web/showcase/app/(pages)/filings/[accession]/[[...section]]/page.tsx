import type { Metadata } from "next";

import { FilingHeading, FilingReader, NoText } from "@/components/filing-reader";
import { Page } from "@/components/page";
import { getFiling } from "@/lib/api/server";
import { companyName } from "@/lib/company-names";
import { formName } from "@/lib/filings";
import { formatDate } from "@/lib/format";
import { itemName } from "@/lib/items";

import { ReportMistake } from "../../../../../components/report-mistake";
import { allReports, sectionHref, wholeSection } from "../../../../../lib/demo";
import { described } from "../../../../../lib/site";

/** The addresses of `sectionHref`. */
type Props = { params: Promise<{ accession: string; section?: string[] }> };

export const dynamicParams = false;

export async function generateStaticParams() {
  return (await allReports()).flatMap(({ accession_no: accession, sections }) => [
    { accession, section: [] },
    ...sections.slice(1).map(({ section_kind }) => ({ accession, section: [section_kind] })),
  ]);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { accession, section } = await params;
  const filing = await getFiling(accession);
  const chosen = filing.sections.find(({ section_kind }) => section_kind === section?.[0]);
  const name = `${filing.ticker} ${filing.form_type}, filed ${formatDate(filing.filing_date)}`;
  const company = companyName(filing.ticker, filing.company_name);
  return described({
    path: `/filings/${accession}${chosen && chosen !== filing.sections[0] ? `/${chosen.section_kind}` : ""}`,
    title: chosen ? `${itemName(chosen.item_code)}: ${name}` : name,
    description: `${chosen ? `${itemName(chosen.item_code)} in the` : "The"} ${formName(filing.form_type).toLowerCase().replace(/\(10-[kq]\)/, (form) => form.toUpperCase())} of ${company}, word for word as it was filed with the SEC.`,
    image: { path: `/share/${filing.ticker}.jpg`, alt: `The newest yearly revenue of ${company}` },
  });
}

export default async function FilingPage({ params }: Props) {
  const { accession, section } = await params;
  const filing = await getFiling(accession);
  const chosen = section?.[0]
    ? filing.sections.find(({ section_kind }) => section_kind === section[0])
    : filing.sections[0];
  return (
    <Page>
      <FilingHeading filing={filing} companyHref={`/companies/${filing.ticker}`} />
      <FilingReader
        filing={filing}
        sections={filing.sections.map((each) => ({
          code: each.item_code,
          href: sectionHref(filing, each),
          hasText: true,
        }))}
        chosen={chosen?.item_code}
        windows={chosen && (await wholeSection(accession, chosen.item_code))}
        instead={
          <NoText filing={filing}>The text of this filing has not been read yet.</NoText>
        }
      />
      <ReportMistake
        path={`/filings/${accession}${section?.[0] ? `/${section[0]}` : ""}`}
        company={companyName(filing.ticker, filing.company_name)}
      />
    </Page>
  );
}
