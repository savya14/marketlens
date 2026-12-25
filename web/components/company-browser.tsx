"use client"; // It filters and sorts the list while the visitor types.

import { useRef, useState } from "react";

import { CompaniesBySector, CompanyTable } from "@/components/company-table";
import { PILL } from "@/components/company-picker";
import { SearchIcon } from "@/components/icons";
import { NothingFound } from "@/components/nothing-found";
import { Swap } from "@/components/swap";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/field";
import { setQuery, useQuery, useTypedText } from "@/lib/address";
import type { CompanyRow } from "@/lib/company-rows";
import { useEarlyChoice, useEarlyText } from "@/lib/early-text";
import { shortLabel } from "@/lib/metrics";
import { askedSector, findCompanies, inSectors, type Sort, sectorSlug, sortCompanies } from "@/lib/search";

/**
 * The companies as a list that can be searched and filtered; the address says how. With `metrics` it is a table that
 * can be sorted by each of them; without, the companies stand under their sectors with their revenue.
 */
export function CompanyBrowser({
  rows,
  metrics,
  list,
  sectorPages,
  reports = [],
  loading = false,
  query,
}: {
  rows: CompanyRow[];
  metrics?: string[];
  /** The address of the page with this list. */
  list: string;
  /** Each sector has a page of its own, and its name leads there. */
  sectorPages?: boolean;
  reports?: string[];
  loading?: boolean;
  /** What the server knows of the address. */
  query?: string;
}) {
  const [text, type] = useTypedText();
  const [sort, setSort] = useState<Sort>(
    // The largest first, as in every list of companies that people know.
    metrics?.includes("revenue") ? { by: "revenue", down: true } : { by: "name", down: false },
  );
  const [narrow, setNarrow] = useState(metrics?.[0] ?? "revenue");
  const inputRef = useRef<HTMLInputElement>(null);
  const sectorRef = useRef<HTMLSelectElement>(null);
  const known = new Set(reports);

  const sector = askedSector(rows, useQuery(query).get("sector"));
  const inSector = rows.filter((row) => sector === undefined || row.sector === sector);
  const found = findCompanies(inSector, text);
  const also = new Map(found.flatMap(({ company, also: name }) => (name ? [[company.ticker, name] as const] : [])));
  const members = found.map(({ company }) => company);
  const valueOf = (ticker: string, metric: string) =>
    rows.find((row) => row.ticker === ticker)?.values[metric]?.value;
  const shown = sortCompanies(members, sort, valueOf);

  const chosen = sector === undefined ? "" : sectorSlug(sector);
  const choose = (slug: string) => setQuery({ sector: slug || undefined });

  useEarlyText(inputRef, type);
  useEarlyChoice(sectorRef, chosen, choose);

  function showAll() {
    type("");
    setQuery({ sector: undefined });
    inputRef.current?.focus();
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 px-4 pt-1 pb-3 noscript:hidden print:hidden">
        <div className="relative min-w-52 flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
          <Input
            ref={inputRef}
            type="search"
            aria-label="Search companies"
            placeholder="Ticker or name"
            autoComplete="off"
            spellCheck={false}
            // The list that comes with the values has a field of its own: what is typed into this one would be lost.
            disabled={loading}
            value={text}
            onChange={({ target }) => type(target.value)}
            className="pl-9"
          />
        </div>
        <NativeSelect
          ref={sectorRef}
          aria-label="Sector"
          disabled={loading}
          value={chosen}
          onChange={({ target }) => choose(target.value)}
          className="w-60 max-w-full @max-lg/main:w-full"
        >
          <option value="">All sectors</option>
          {inSectors(rows).map(({ sector: name, companies }) =>
            name === null ? null : (
              <option key={name} value={sectorSlug(name)}>
                {name} ({companies.length})
              </option>
            ),
          )}
        </NativeSelect>
        {metrics && (
          <NativeSelect
            aria-label="Value"
            disabled={loading}
            value={narrow}
            onChange={({ target }) => {
              setNarrow(target.value);
              if (metrics.includes(sort.by)) setSort({ by: target.value, down: sort.down });
            }}
            className="w-full @[43rem]/main:hidden"
          >
            {metrics.map((metric) => (
              <option key={metric} value={metric}>
                {shortLabel(metric)}
              </option>
            ))}
          </NativeSelect>
        )}
      </div>
      <p role="status" className="sr-only">
        {(text.trim() !== "" || sector !== undefined) && `${found.length} of ${rows.length} companies`}
      </p>
      {rows.length === 0 ? (
        <p className="border-t border-line px-4 py-6 text-sm text-ink-2">
          No companies yet. They come with the first update.
        </p>
      ) : (
        <Swap name={[narrow, ...shown.map(({ ticker }) => ticker)].join(" ")} how="rows">
          {found.length === 0 ? (
            <div className="border-t border-line px-4 py-6">
              <NothingFound
                text={text}
                companies={rows}
                all={<Button onClick={showAll}>See all {rows.length}</Button>}
                offer={(_, name) => (
                  <button type="button" onClick={() => type(name)} className={PILL}>
                    {name}
                  </button>
                )}
              />
            </div>
          ) : metrics ? (
            <CompanyTable
              rows={shown}
              metrics={metrics}
              narrow={narrow}
              sort={sort}
              // A value begins with the largest, a name with the first letter.
              onSort={(by) => setSort({ by, down: sort.by === by ? !sort.down : metrics.includes(by) })}
              also={also}
              reports={known}
              loading={loading}
            />
          ) : (
            <CompaniesBySector rows={shown} all={rows} list={list} sectorPages={sectorPages} also={also} reports={known} />
          )}
        </Swap>
      )}
    </>
  );
}
