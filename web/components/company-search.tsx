"use client"; // It filters and sorts the list while the visitor types.

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CompaniesBySector, CompanyTable, type Revenues } from "@/components/company-table";
import { CloseIcon, SearchIcon } from "@/components/icons";
import { SecLink } from "@/components/text-link";
import { Button, buttonStyle } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { ButtonSegments } from "@/components/ui/segments";
import type { Schemas } from "@/lib/api/client";
import { useEarlyText } from "@/lib/early-text";
import { matchCompanies, type Sort, sortCompanies } from "@/lib/search";

const EDGAR = "https://www.sec.gov/edgar/search/";

/** All companies, or those of one sector, with a field that finds one of them. */
export function CompanySearch({
  companies,
  sector,
  revenues,
  reports,
}: {
  companies: Schemas["CompanyItem"][];
  sector?: string;
  revenues?: Revenues;
  reports?: ReadonlySet<string>;
}) {
  const [text, setText] = useState("");
  const [sort, setSort] = useState<Sort>({ by: "name", down: false });
  const grouped = sector === undefined && companies.some((company) => company.sector !== null);
  const [view, setView] = useState<"sectors" | "list">("sectors");
  const inputRef = useRef<HTMLInputElement>(null);
  const found = matchCompanies(companies, text);

  useEarlyText(inputRef, setText);
  useEffect(() => {
    // Not on a touch screen, where the keyboard would cover half of the page, and not while somebody goes through
    // the sectors with the keyboard.
    if (window.matchMedia("(pointer: fine)").matches && !document.activeElement?.closest("nav")) {
      inputRef.current?.focus({ preventScroll: true });
    }
  }, []);

  const list = { revenues, reports };
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-2.5 noscript:hidden">
        <div className="relative min-w-52 flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-ink-3" />
          <Input
            ref={inputRef}
            type="search"
            aria-label="Search companies"
            placeholder="Ticker or name"
            autoComplete="off"
            spellCheck={false}
            value={text}
            onChange={(event) => setText(event.target.value)}
            className="h-11 pl-11 text-base"
          />
        </div>
        {grouped && (
          <ButtonSegments
            label="Order"
            options={{ sectors: "By sector", list: "As a list" }}
            chosen={view}
            onChoose={setView}
            className="h-11"
          />
        )}
      </div>
      {sector !== undefined && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-4 py-2.5 text-sm text-ink-2">
          {companies.length === 1 ? "One company in" : `${companies.length} companies in`}
          <Link
            href="/"
            prefetch={false}
            aria-label={`${sector}: show all sectors again`}
            className={buttonStyle({ variant: "soft" }, "h-7 gap-1.5 rounded-full px-3 pr-2 pointer-coarse:h-11")}
          >
            {sector}
            <CloseIcon className="size-3.5 text-ink-3" />
          </Link>
        </p>
      )}
      <p role="status" className="sr-only">
        {text.trim() !== "" && `${found.length} of ${companies.length} companies`}
      </p>
      {companies.length === 0 ? (
        <p className="px-4 py-6 text-sm text-ink-2">No companies yet. They come with the first update.</p>
      ) : found.length === 0 ? (
        <div className="px-4 py-6 text-sm text-ink-2">
          <p className="text-base font-medium text-ink">No company matches “{text.trim()}”.</p>
          <p className="mt-1 max-w-text">
            {sector === undefined ? "MarketLens has" : `This list has only ${sector}:`} {companies.length}{" "}
            {companies.length === 1 ? "company" : "companies"}. The filings of all others are on{" "}
            <SecLink href={EDGAR}>EDGAR, the search of the SEC</SecLink>.
          </p>
          <Button
            onClick={() => {
              setText("");
              inputRef.current?.focus();
            }}
            className="mt-4"
          >
            Show all companies
          </Button>
        </div>
      ) : grouped && view === "sectors" ? (
        <CompaniesBySector companies={found} {...list} />
      ) : (
        <CompanyTable
          companies={sortCompanies(found, sort, revenues)}
          sort={sort}
          onSort={(by) => setSort({ by, down: sort.by === by ? !sort.down : by === "revenue" })}
          oneSector={!grouped}
          {...list}
        />
      )}
    </>
  );
}
