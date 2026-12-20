import type { Metadata } from "next";

import { TextLink } from "@/components/text-link";

export const metadata: Metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <>
      <h1 className="text-2xl font-semibold">Not found</h1>
      <p className="mt-2 text-muted-foreground">
        There is no such company or filing here. MarketLens covers 50 US companies.{" "}
        <TextLink href="/">See the list</TextLink>.
      </p>
    </>
  );
}
