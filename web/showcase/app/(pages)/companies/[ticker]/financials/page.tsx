import type { Metadata } from "next";

import { getCompanies } from "@/lib/api/server";

import { describeFinancials, FinancialsPage } from "../../../../../components/financials-page";

type Props = { params: Promise<{ ticker: string }> };

export const dynamicParams = false;

export async function generateStaticParams() {
  return (await getCompanies()).map(({ ticker }) => ({ ticker }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return describeFinancials((await params).ticker, "annual");
}

export default async function FinancialsByYear({ params }: Props) {
  return <FinancialsPage ticker={(await params).ticker} period="annual" />;
}
