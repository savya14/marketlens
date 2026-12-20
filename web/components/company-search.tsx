"use client"; // It filters the list while the visitor types.

import { useState } from "react";

import { CompanyTable } from "@/components/company-table";
import { Input } from "@/components/ui/field";
import type { Schemas } from "@/lib/api/client";
import { matchCompanies } from "@/lib/search";

export function CompanySearch({ companies }: { companies: Schemas["CompanyItem"][] }) {
  const [text, setText] = useState("");
  const found = matchCompanies(companies, text);
  return (
    <>
      <Input
        type="search"
        aria-label="Search companies"
        placeholder="Ticker or name"
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="mb-2 max-w-sm"
      />
      <p role="status" className="mb-2 text-sm text-muted-foreground">
        {found.length} of {companies.length} companies
      </p>
      <div className="max-h-96 overflow-y-auto rounded-md border">
        <CompanyTable companies={found} />
      </div>
    </>
  );
}
