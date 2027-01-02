import type { Metadata } from "next";
import type { ReactNode } from "react";

import { CopyButton } from "@/components/copy-button";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { SecLink } from "@/components/text-link";
import { getCompanies } from "@/lib/api/server";
import { REPOSITORY } from "@/lib/links";

import { Command } from "../../../components/command";
import { ShareButton } from "../../../components/share-button";
import { Tour } from "../../../components/tour";
import { installCommand, isTrial, setting } from "../../../lib/demo";
import { APP_ADDRESS, APP_FOLDER, CARE, NEEDS, OTHER_PORT } from "../../../lib/install";
import { described } from "../../../lib/site";

export const metadata: Metadata = described({
  path: "/install",
  title: "Install",
  description:
    "Install the full MarketLens app on macOS or Linux with one command: what it needs, what happens, and how to stop, update and remove it.",
});

const STEPS: [title: string, about: string][] = [
  ["Paste the command", "Start Docker, open a terminal, paste the command and press Enter."],
  ["It checks your computer", "Docker, memory, disk and the port. If something is missing, it stops and says what to do."],
  [
    "It asks for an email address",
    "The SEC wants a contact address in every request for new reports. Yours stays on your computer and goes to the SEC only. Press Enter to leave it out: then the app shows the reports it comes with.",
  ],
  [
    "It downloads and starts",
    `About 1.2 GB the first time. When it is ready, it prints the address: ${APP_ADDRESS}`,
  ],
];

const DIFFERENCES: [what: string, site: string, app: string][] = [
  ["Reports", "the newest annual and quarterly one", "every one since 2019"],
  ["New reports", "once a day", "when you open it, if you gave an address"],
  ["API for your own programs", "no", "yes, with the same data"],
  ["Where it runs", "on GitHub", "on your computer, and it answers only there"],
];

function Part({ id, title, className, children }: { id: string; title: string; className?: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className={className}>
      <h2 id={id} className="mb-4 font-display text-heading">
        {title}
      </h2>
      {children}
    </section>
  );
}

export default async function InstallPage() {
  const { length } = await getCompanies();
  const release = setting("SHOWCASE_RELEASE");
  const command = installCommand(release);
  const troubles: [title: string, about: string, command?: string][] = [
    ["It stopped halfway", "Run the same command again. It keeps what is there and does the rest."],
    ["Docker does not answer", "Start Docker, then run the command again. On Linux, your user must be allowed to use it."],
    ["Too little memory", "Docker must be allowed to use 2 GB. On a Mac: Docker Desktop, Settings, Resources."],
    [
      "Port 8080 is taken",
      `Choose another one. The app is then at http://localhost:${OTHER_PORT}`,
      installCommand(release, OTHER_PORT),
    ],
  ];
  return (
    <Page>
      <PageHead title="Install MarketLens">
        The full app on your own computer, with every annual and quarterly report of {length} companies since 2019. It is free
        and open source.
      </PageHead>

      <section aria-label="The command" className="panel overflow-clip">
        <div className="p-4 @2xl/main:p-6">
          <pre className="rounded-window bg-well p-4 font-mono text-caption/6 wrap-anywhere whitespace-pre-wrap">
            <code className="block">{command}</code>
          </pre>
          <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-caption text-ink-2">
            <CopyButton text={command} variant="primary" className="h-10 px-4 pointer-coarse:h-11">
              Copy the command
            </CopyButton>
            <SecLink href={`${REPOSITORY}/blob/main/ops/install.sh`}>Read what the script does</SecLink>
            {isTrial(release) && <span>{release} is a trial release.</span>}
          </div>
          <div className="mt-4 rounded-window bg-film-soft p-4 text-sm md:hidden">
            <p>The app is installed on a computer, not on a phone. Send the link to yourself for later.</p>
            <ShareButton />
          </div>
        </div>
        <dl className="grid grid-cols-2 border-t border-line @3xl/main:grid-cols-4">
          {NEEDS.map(([need, about]) => (
            <div key={need} className="-mt-px -ml-px border-t border-l border-line px-4 py-4 @2xl/main:px-6">
              <dt className="font-semibold">{need}</dt>
              <dd className="mt-0.5 text-caption text-ink-2">{about}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="mt-10 grid gap-x-12 gap-y-10 @4xl/main:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Part id="steps" title="What happens">
          <ol>
            {STEPS.map(([title, about], at) => (
              <li key={title} className="group relative grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-4 pb-6 last:pb-0">
                {/* The line from this step to the next one. */}
                <span aria-hidden className="absolute top-8 bottom-1 left-3.5 w-px bg-line group-last:hidden" />
                <span
                  aria-hidden
                  className="grid size-7 place-items-center rounded-full bg-film-soft text-caption font-semibold text-film"
                >
                  {at + 1}
                </span>
                <div>
                  <h3 className="leading-7 font-medium">{title}</h3>
                  <p className="mt-0.5 max-w-text text-sm text-ink-2">{about}</p>
                </div>
              </li>
            ))}
          </ol>
        </Part>
        <Part id="film" title="See what it does">
          <Tour id="tour" />
        </Part>
      </div>

      <Part id="care" title="Afterwards" className="mt-12">
        <ul className="border-b border-line">
          {CARE.map(({ title, about, command }) => (
            <li
              key={title}
              className="grid items-center gap-x-10 gap-y-3 border-t border-line py-4 @3xl/main:grid-cols-2"
            >
              <div>
                <h3 className="font-medium">{title}</h3>
                <p className="mt-0.5 max-w-text text-sm text-pretty text-ink-2">{about}</p>
              </div>
              {command ? (
                <Command text={command} label={`Copy the command: ${title}`} />
              ) : (
                <div>
                  <CopyButton text={installCommand(release)}>Copy the install command</CopyButton>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Part>

      <Part id="difference" title="This site or the app?" className="mt-12">
        <table className="w-full table-fixed text-left text-sm">
          <thead>
            <tr className="text-caption text-ink-2">
              <td />
              <th scope="col" className="py-2 pr-4 font-normal">
                This site
              </th>
              <th scope="col" className="py-2 font-normal">
                The app
              </th>
            </tr>
          </thead>
          <tbody className="border-b border-line">
            {DIFFERENCES.map(([what, site, app]) => (
              <tr key={what} className="border-t border-line align-top">
                <th scope="row" className="py-3 pr-4 font-medium">
                  {what}
                </th>
                <td className="py-3 pr-4 text-ink-2">{site}</td>
                <td className="py-3">{app}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Part>

      <Part id="help" title="If it stops" className="mt-12">
        <dl className="grid gap-x-10 gap-y-6 @3xl/main:grid-cols-2">
          {troubles.map(([title, about, fix]) => (
            <div key={title}>
              <dt className="font-medium">{title}</dt>
              <dd className="mt-0.5 max-w-text text-sm text-pretty text-ink-2">
                {about}
                {fix && <Command text={fix} label="Copy the command for another port" className="mt-3 text-ink" />}
              </dd>
            </div>
          ))}
        </dl>
        <p className="mt-6 text-sm text-ink-2">
          The app is in the folder <code className="font-mono text-caption">{APP_FOLDER}</code>. If something else goes
          wrong, <SecLink href={`${REPOSITORY}/issues/new`}>tell us on GitHub</SecLink>.
        </p>
      </Part>
    </Page>
  );
}
