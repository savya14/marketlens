"use client"; // One file answers for every address, so only the browser knows which one was asked for.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";

import { CompanyPicker, type Listed, PILL } from "@/components/company-picker";
import { NothingFound } from "@/components/nothing-found";
import { Notice } from "@/components/notice";
import { useGo } from "@/components/travel";
import { buttonStyle } from "@/components/ui/button";

import { askedCompany } from "../lib/asked";

const never = () => () => {};

/** What is said for an address that does not exist: about the company in it if it names one, and always a search. */
export function NotHere({ companies }: { companies: Listed[] }) {
  const router = useRouter();
  const go = useGo();
  const path = useSyncExternalStore(
    never,
    () => window.location.pathname,
    () => "",
  );
  const asked = askedCompany(path);
  const all = (
    <Link href="/companies" prefetch={false} className={buttonStyle({ variant: "primary" })}>
      See all {companies.length}
    </Link>
  );
  return (
    <Notice
      title={asked === undefined ? "This page does not exist" : "This company is not here"}
      actions={
        <>
          {all}
          <Link href="/dashboard" prefetch={false} className={buttonStyle()}>
            Open the dashboard
          </Link>
        </>
      }
    >
      {asked === undefined ? (
        <p>
          The address may be old or mistyped. Reports are replaced here when a company files a newer one, so a link
          to an older report can end here too.
        </p>
      ) : (
        <NothingFound
          text={asked}
          companies={companies}
          offer={({ ticker }, name) => (
            <Link href={`/companies/${ticker}`} prefetch={false} className={PILL}>
              {name}
            </Link>
          )}
        />
      )}
      <CompanyPicker
        companies={companies}
        label="Find a company"
        placeholder={`Search ${companies.length} US companies`}
        onNear={(ticker) => router.prefetch(`/companies/${ticker}`)}
        onChoose={(ticker) => go(`/companies/${ticker}`)}
        className="max-w-100 pt-3 noscript:hidden"
      />
    </Notice>
  );
}
