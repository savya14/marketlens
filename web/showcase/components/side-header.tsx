"use client"; // The places and the companies are in the script once, and not in each of the many pages.

import { createContext, type ReactNode, useContext } from "react";

import type { Listed } from "@/components/company-picker";
import { SiteHeader } from "@/components/site-header";

import { PLACES } from "./places";

const Companies = createContext<Listed[]>([]);

/** Gives all companies to the sidebar, which the pages have in different layouts. */
export function WithCompanies({ companies, children }: { companies: Listed[]; children: ReactNode }) {
  return <Companies value={companies}>{children}</Companies>;
}

export function SideHeader() {
  return <SiteHeader places={PLACES} companies={useContext(Companies)} />;
}
