import type { Metadata } from "next";

import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { SecLink } from "@/components/text-link";
import { apiGet } from "@/lib/api/server";
import { REPOSITORY } from "@/lib/links";

import { Evidence } from "../../../components/evidence";
import { ScrollFollower } from "../../../components/scroll-follower";
import { inWords, story } from "../../../lib/story";
import { described } from "../../../lib/site";

export const metadata: Metadata = described({
  path: "/how-it-is-built",
  title: "How it is built",
  description:
    "The parts of MarketLens and what was measured: figures, sections, a load test, a release check and tests, each with its date and conditions.",
});

/** "How the parts fit" of docs/STATUS.md, in five sentences. */
const PARTS: [part: string, sentence: string][] = [
  ["Workers", "Celery workers find the reports of each company at SEC EDGAR, download them, cut out their sections and take their figures."],
  ["Database", "Postgres keeps the text, every reported figure, and the filing that each of them came from."],
  ["Redis", "Redis carries the queue of the workers, their locks, and the limit of requests that the SEC allows."],
  ["API", "A FastAPI service answers questions about companies, figures and filings, and it is the only way to the data."],
  ["Pages", "Next.js makes the pages from the API: in the full app when they are asked for, and for this site once a day as finished files."],
];

const LINKS: [text: string, href: string][] = [
  ["The code", REPOSITORY],
  ["The specs", `${REPOSITORY}/tree/main/docs/specs`],
  ["The decision log", `${REPOSITORY}/blob/main/docs/decision-log.md`],
];

export default async function HowItIsBuiltPage() {
  const [told, { newest_filing }] = await Promise.all([story(), apiGet("/v1/status", {})]);
  return (
    <Page>
      <PageHead title="How it is built">
        For everybody who wants to look behind the pages: the parts, and what was measured.
      </PageHead>
      <section aria-labelledby="parts" className="mt-8">
        <h2 id="parts" className="font-display text-heading">
          Five parts
        </h2>
        <ol className="mt-4 border-b border-line">
          {PARTS.map(([part, sentence]) => (
            <li
              key={part}
              className="grid gap-x-10 gap-y-1 border-t border-line py-4 @2xl/main:grid-cols-[10rem_minmax(0,1fr)]"
            >
              <h3 className="font-medium">{part}</h3>
              <p className="max-w-text text-ink-2">{sentence}</p>
            </li>
          ))}
        </ol>
        <p className="mt-5 flex flex-wrap gap-x-7 gap-y-2">
          {LINKS.map(([text, href]) => (
            <SecLink key={href} href={href}>
              {text}
            </SecLink>
          ))}
        </p>
      </section>
      <Evidence example={inWords(told)} newest={newest_filing} refreshed={process.env.SHOWCASE_REFRESHED} />
      <ScrollFollower />
    </Page>
  );
}
