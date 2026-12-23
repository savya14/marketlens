"use client"; // It goes to the company that the visitor chooses.

import { useRouter } from "next/navigation";

import { CompanyPicker, type Listed } from "@/components/company-picker";

/** The main action of the start page. The companies come with the page: the showcase has no API to ask. */
export function HeroSearch({ companies }: { companies: Listed[] }) {
  const router = useRouter();
  return (
    <CompanyPicker
      companies={companies}
      label="Find a company"
      placeholder={`Company or ticker, like ${companies.at(-1)?.ticker}`}
      none={`This site has ${companies.length} companies, and the full app has 50.`}
      onChoose={(ticker) => router.push(`/companies/${ticker}`)}
      className="ground-paper [--focus:var(--on-film-deep)]"
      inputClassName="h-14 border-transparent pl-11 text-base pointer-coarse:h-14"
    />
  );
}
