"use client"; // On GitHub Pages one file answers for every address, so only the browser knows which one was asked for.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useSyncExternalStore } from "react";

import { CompanyPicker, type Listed, PILL } from "@/components/company-picker";
import { NothingFound } from "@/components/nothing-found";
import { Notice } from "@/components/notice";
import { useGo } from "@/components/travel";
import { buttonStyle } from "@/components/ui/button";
import { askedCompany } from "@/lib/asked";
import { companyName } from "@/lib/company-names";
import { companiesMeant } from "@/lib/search";

const never = () => () => {};

/** What is said for an address that does not exist: about the company in it if it names one, and always a search. */
export function NotHere({
  companies,
  all,
  other,
  prepares = false,
  children,
}: {
  companies: Listed[];
  /** The address of the list of all companies. */
  all: string;
  /** A second way on. */
  other: { href: string; label: string };
  /** The page of a company is loaded as soon as the search points at it. */
  prepares?: boolean;
  /** What is said when the address names no company. */
  children: ReactNode;
}) {
  const router = useRouter();
  const go = useGo();
  const path = useSyncExternalStore(
    never,
    () => window.location.pathname,
    () => "",
  );
  const asked = askedCompany(path);
  const meant = asked === undefined ? [] : companiesMeant(companies, asked);
  const offer = ({ ticker }: Listed, name: string) => (
    <Link key={ticker} href={`/companies/${ticker}`} prefetch={false} className={PILL}>
      {name}
    </Link>
  );
  return (
    <Notice
      title={asked === undefined || meant.length > 0 ? "This page does not exist" : "This company is not here"}
      actions={
        <>
          <Link href={all} prefetch={false} className={buttonStyle({ variant: "primary" })}>
            See all {companies.length || "companies"}
          </Link>
          <Link href={other.href} prefetch={false} className={buttonStyle()}>
            {other.label}
          </Link>
        </>
      }
    >
      {asked === undefined ? (
        children
      ) : meant.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2 text-base text-ink">
          <span>Did you mean: </span>
          {meant.map((company) => offer(company, companyName(company.ticker, company.name)))}
        </div>
      ) : (
        <NothingFound text={asked} companies={companies} offer={offer} />
      )}
      {companies.length > 0 && (
        <CompanyPicker
          companies={companies}
          label="Find a company"
          placeholder={`Search ${companies.length} US companies`}
          onNear={prepares ? (ticker) => router.prefetch(`/companies/${ticker}`) : undefined}
          onChoose={(ticker) => go(`/companies/${ticker}`)}
          className="mt-6 max-w-100 noscript:hidden"
        />
      )}
    </Notice>
  );
}
