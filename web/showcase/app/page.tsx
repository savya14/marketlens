import { TextLink } from "@/components/text-link";
import { getCompanies } from "@/lib/api/server";

import { installCommand, isTrial, newestReports, REPOSITORY, setting } from "../lib/demo";

/** Measured on the full app with 50 companies on 2026-12-23 (docs/STATUS.md; the last one: launch.md 10.1). */
const MEASURED: [string, string][] = [
  ["1,593", "annual and quarterly reports read, of 50 companies"],
  ["99.0%", "of the annual reports: risk factors and management's discussion both found"],
  ["98.0%", "of the quarterly reports: management's discussion found"],
  ["721,276", "figures from the companies' own XBRL data, each with its filing"],
  ["22 ms", "or less for 95 of 100 pages, at 50 requests a second on a MacBook Air M4"],
];

export default async function ShowcasePage() {
  const release = setting("SHOWCASE_RELEASE");
  const [companies, reports] = await Promise.all([getCompanies(), newestReports()]);
  return (
    <>
      <h1 className="text-2xl font-semibold">
        SEC filings and financials, with the source of every number
      </h1>
      <p className="mt-2 max-w-2xl text-muted-foreground">
        MarketLens reads the annual and quarterly reports that US companies file with the SEC. It
        takes the numbers from their XBRL data and the text of their main sections, and links each
        one to the filing it came from.
      </p>
      <p className="mt-2 mb-10 max-w-2xl text-muted-foreground">
        This site is a small part of it: real data of {companies.length} companies, made by the real
        app and refreshed every day. The app itself runs on your own computer.
      </p>

      <section aria-labelledby="tour" className="mb-12">
        <h2 id="tour" className="mb-3 text-lg font-semibold">
          The full app in one minute
        </h2>
        {/* Next adds the folder of the site to links, but not to these two addresses. */}
        <video
          controls
          playsInline
          preload="none"
          width={1920}
          height={1080}
          poster="/marketlens/tour.jpg"
          src="/marketlens/tour.mp4"
          aria-describedby="tour-text"
          className="h-auto w-full rounded-md border"
        />
        <p id="tour-text" className="mt-3 max-w-2xl text-sm text-muted-foreground">
          Without sound. It shows the search for a company, its key figures and their sources, all
          metrics by quarter, a comparison of three companies, the risk factors of an annual report,
          the same data from the API, and the command that installs it all.
        </p>
      </section>

      <section aria-labelledby="demos" className="mb-12">
        <h2 id="demos" className="mb-3 text-lg font-semibold">
          Three things to look at
        </h2>
        <ul className="grid gap-4 md:grid-cols-3">
          <Demo
            title="A company"
            about="Its key figures over five years. Each number opens the filing it came from."
          >
            {companies.map(({ ticker }) => (
              <TextLink key={ticker} href={`/companies/${ticker}`}>
                {ticker}
              </TextLink>
            ))}
          </Demo>
          <Demo
            title="A comparison"
            about="One metric of all of them side by side, with the day each fiscal year ended."
          >
            <TextLink href="/compare">Compare the companies</TextLink>
          </Demo>
          <Demo title="A filing" about="The main sections of each company's newest report, as text.">
            {reports.map(({ accession_no, form_type, ticker }) => (
              <TextLink key={accession_no} href={`/filings/${accession_no}`}>
                {ticker} {form_type}
              </TextLink>
            ))}
          </Demo>
        </ul>
      </section>

      <section aria-labelledby="measured" className="mb-12">
        <h2 id="measured" className="mb-3 text-lg font-semibold">
          Measured, not promised
        </h2>
        <dl className="max-w-2xl space-y-3">
          {MEASURED.map(([number, about]) => (
            <div key={number} className="sm:flex sm:gap-4">
              <dt className="shrink-0 font-semibold tabular-nums sm:w-40">{number}</dt>
              <dd className="text-muted-foreground">{about}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-sm text-muted-foreground">
          The full app, on December 23, 2026. What is known to be wrong or missing is{" "}
          <ExternalLink href={`${REPOSITORY}/blob/main/docs/STATUS.md`}>written down</ExternalLink>.
        </p>
      </section>

      <section aria-labelledby="install" className="mb-12">
        <h2 id="install" className="mb-3 text-lg font-semibold">
          Install the full app
        </h2>
        <p className="mb-3 max-w-2xl text-muted-foreground">
          For macOS and Linux. It needs Docker, 2 GB of memory and 7 GB of disk, and comes with the
          data of 50 companies. It can be reached from your own computer only.
        </p>
        <pre className="rounded-md border bg-muted p-3 text-sm wrap-anywhere whitespace-pre-wrap">
          <code>{installCommand(release)}</code>
        </pre>
        <p className="mt-3 text-sm text-muted-foreground">
          {isTrial(release) && `${release} is a trial release. `}
          The code is on <ExternalLink href={REPOSITORY}>GitHub</ExternalLink>.
        </p>
      </section>

      <section aria-labelledby="not-yet">
        <h2 id="not-yet" className="mb-3 text-lg font-semibold">
          What it does not do
        </h2>
        <p className="max-w-2xl text-muted-foreground">
          It gives no investment advice. It has no share prices, and it cannot answer questions about
          a filing yet.
        </p>
      </section>
    </>
  );
}

type DemoProps = { title: string; about: string; children: React.ReactNode };

function Demo({ title, about, children }: DemoProps) {
  return (
    <li className="rounded-md border p-4">
      <h3 className="font-semibold">{title}</h3>
      <p className="mt-1 mb-3 text-sm text-muted-foreground">{about}</p>
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">{children}</p>
    </li>
  );
}

function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} className="underline underline-offset-4">
      {children}
    </a>
  );
}
