import type { Metadata } from "next";

import { FilingHeading } from "@/components/filing-heading";
import { SectionText } from "@/components/section-text";
import { TextLink } from "@/components/text-link";
import { getFiling } from "@/lib/api/server";
import { formatDate } from "@/lib/format";
import { itemName, itemNumber } from "@/lib/items";

import { allReports, sectionHref, wholeSection } from "../../../../lib/demo";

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
  const filing = await getFiling((await params).accession);
  return { title: `${filing.ticker} ${filing.form_type}, filed ${formatDate(filing.filing_date)}` };
}

export default async function FilingPage({ params }: Props) {
  const { accession, section } = await params;
  const filing = await getFiling(accession);
  const chosen = section?.[0]
    ? filing.sections.find(({ section_kind }) => section_kind === section[0])
    : filing.sections[0];
  if (chosen === undefined) {
    return (
      <>
        <FilingHeading filing={filing} />
        <p>The text of this filing has not been read yet. The original is on sec.gov.</p>
      </>
    );
  }
  return (
    <>
      <FilingHeading filing={filing} />
      <div className="gap-10 md:grid md:grid-cols-[14rem_1fr]">
        <nav aria-label="Sections" className="mb-8 text-sm">
          <ul className="space-y-3">
            {filing.sections.map((each) => ({ ...each, href: sectionHref(filing, each) })).map(({ item_code, href }) => (
              <li key={item_code}>
                {item_code === chosen.item_code ? (
                  <span aria-current="page" className="font-semibold">
                    {itemNumber(item_code)}
                  </span>
                ) : (
                  <TextLink href={href}>{itemNumber(item_code)}</TextLink>
                )}
                <span className="block text-muted-foreground">{itemName(item_code)}</span>
              </li>
            ))}
          </ul>
        </nav>
        <article className="min-w-0">
          <h2 className="mb-1 text-lg font-semibold">
            {itemNumber(chosen.item_code)}: {itemName(chosen.item_code)}
          </h2>
          <p className="mb-5 text-sm text-muted-foreground">
            Plain text taken from the filing. Tables lose their columns; see the original for their
            layout.
          </p>
          <SectionText initial={await wholeSection(accession, chosen.item_code)} />
        </article>
      </div>
    </>
  );
}
