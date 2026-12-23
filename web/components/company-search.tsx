"use client"; // It filters and sorts the list while the visitor types.

import { type ReactNode, useEffect, useRef, useState } from "react";

import { CompaniesBySector, CompanyTable } from "@/components/company-table";
import { SearchIcon } from "@/components/icons";
import { SecLink } from "@/components/text-link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { ButtonSegments } from "@/components/ui/segments";
import type { Schemas } from "@/lib/api/client";
import { matchCompanies, type Sort, sortCompanies } from "@/lib/search";

const EDGAR = "https://www.sec.gov/edgar/search/";

/** `children` is what stands above the field. */
export function CompanySearch({
  companies,
  children,
}: {
  companies: Schemas["CompanyItem"][];
  children: ReactNode;
}) {
  const [text, setText] = useState("");
  const [sort, setSort] = useState<Sort>({ by: "ticker", down: false });
  const inSectors = companies.some(({ sector }) => sector !== null);
  const [view, setView] = useState<"sectors" | "list">(inSectors ? "sectors" : "list");
  const inputRef = useRef<HTMLInputElement>(null);
  const found = matchCompanies(companies, text);

  useEffect(() => {
    // Not on a touch screen, where the keyboard would cover half of the page.
    if (window.matchMedia("(pointer: fine)").matches) {
      inputRef.current?.focus({ preventScroll: true });
    }
  }, []);

  return (
    <>
      {children}
      <div className="relative mt-5 noscript:hidden">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-ink-3" />
        <Input
          ref={inputRef}
          type="search"
          aria-label="Search companies"
          placeholder="Ticker or name"
          autoComplete="off"
          spellCheck={false}
          value={text}
          onChange={(event) => setText(event.target.value)}
          className="h-12 pl-11 text-base pointer-coarse:h-12"
        />
      </div>
      <div className="mt-4 mb-2 flex min-h-9 items-center justify-between gap-4">
        {inSectors && (
          <ButtonSegments
            label="Order"
            options={{ sectors: "By sector", list: "As a list" }}
            chosen={view}
            onChoose={setView}
            className="noscript:hidden"
          />
        )}
        <p role="status" className="ml-auto text-caption text-ink-2">
          {text.trim() !== "" && `${found.length} of ${companies.length} companies`}
        </p>
      </div>
      {view === "sectors" ? (
        <CompaniesBySector companies={found} />
      ) : (
        <CompanyTable
          companies={sortCompanies(found, sort)}
          sort={sort}
          onSort={(by) => setSort({ by, down: sort.by === by && !sort.down })}
        />
      )}
      {found.length === 0 && (
        <div className="mt-2 max-w-text text-sm text-ink-2">
          <p>
            MarketLens has {companies.length} companies. The filings of all others are on{" "}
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
      )}
    </>
  );
}
