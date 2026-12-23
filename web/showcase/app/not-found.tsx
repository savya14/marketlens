import type { Metadata } from "next";

import { TextLink } from "@/components/text-link";

export const metadata: Metadata = { title: "Not found" };

/** GitHub Pages shows it for every address it does not have, as 404.html. */
export default function NotFound() {
  return (
    <>
      <h1 className="text-2xl font-semibold">Not found</h1>
      <p className="mt-2 text-muted-foreground">
        This small showcase does not have that page. The full app has all companies and filings.{" "}
        <TextLink href="/">See what is here</TextLink>.
      </p>
    </>
  );
}
