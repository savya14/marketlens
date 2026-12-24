"use client"; // It searches while the visitor types.

import Link from "next/link";
import { useRouter } from "next/navigation";

import { SearchButton } from "@/components/command-palette";
import { CompanyPicker, type Listed } from "@/components/company-picker";
import { ArrowIcon } from "@/components/icons";
import { useGo } from "@/components/travel";
import { buttonStyle } from "@/components/ui/button";
import { companyName } from "@/lib/company-names";

/** Three that everybody knows, of three kinds; as many of them as this site has. */
const EXAMPLES = ["AAPL", "JPM", "WMT"];
/** As short as people say it, in a sentence of examples. */
const SPOKEN: Partial<Record<string, string>> = { JPM: "JPMorgan" };

const LINK = "underline decoration-current/45 underline-offset-3 transition-colors hover:decoration-current";

/** The main actions of the start page: find a company, or see all of them side by side. */
export function HeroSearch({ companies }: { companies: Listed[] }) {
  const router = useRouter();
  const go = useGo();
  const open = (ticker: string) => `/companies/${ticker}`;
  const placeholder = `Search ${companies.length} US companies`;
  const examples = EXAMPLES.filter((wanted) => companies.some(({ ticker }) => ticker === wanted));
  return (
    <div className="mx-auto w-full max-w-135">
      <div className="hero-pill rounded-panel bg-card text-ink noscript:hidden">
        <CompanyPicker
          companies={companies}
          label="Find a company"
          placeholder={placeholder}
          all={
            <Link href="/companies" prefetch={false} className={buttonStyle()}>
              See all {companies.length}
            </Link>
          }
          onNear={(ticker) => router.prefetch(open(ticker))}
          onChoose={(ticker) => go(open(ticker))}
          className="text-left max-sm:hidden"
          inputClassName="h-13 border-transparent bg-transparent pl-11 text-base hover:border-transparent focus-visible:-outline-offset-2 pointer-coarse:h-13"
        />
        {/* On a phone the same search is a sheet, with room for its results above the keyboard. */}
        <SearchButton look="large" className="sm:hidden">
          {placeholder}
        </SearchButton>
      </div>
      <p className="hero-note mt-4 text-sm">
        {examples.length === EXAMPLES.length && (
          <>
            Try{" "}
            {examples.map((ticker, at) => (
              <span key={ticker}>
                {at > 0 && (at === examples.length - 1 ? " or " : ", ")}
                <Link href={open(ticker)} prefetch={false} className={LINK}>
                  {SPOKEN[ticker] ?? companyName(ticker)}
                </Link>
              </span>
            ))}
            {" · "}
          </>
        )}
        <Link href="/companies" prefetch={false} className={LINK}>
          See all {companies.length}
        </Link>
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-x-6 gap-y-3">
        <Link href="/dashboard" prefetch={false} className={buttonStyle({ size: "large" }, "hero-button gap-2.5")}>
          Open the dashboard
          <ArrowIcon />
        </Link>
        <Link href="/#install" prefetch={false} className={`hero-note inline-flex min-h-11 items-center text-sm ${LINK}`}>
          Install the app
        </Link>
      </div>
    </div>
  );
}
