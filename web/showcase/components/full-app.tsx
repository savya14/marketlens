import { CopyButton } from "@/components/copy-button";
import { ALONE, SecLink } from "@/components/text-link";
import { cn } from "@/lib/utils";

import { installCommand, isTrial, REPOSITORY, setting } from "../lib/demo";
import { Section, SectionHead } from "./section";
import { ShareButton } from "./share-button";

const NEEDS = [
  ["macOS or Linux", "on your own computer"],
  ["Docker", "it runs in containers"],
  ["2 GB of memory", "while it runs"],
  ["7 GB of disk", "with the data of 50 companies"],
] as const;

/** How to get all of it, and what it looks like. On a phone it can only be passed on to a computer. */
export function FullApp() {
  const release = setting("SHOWCASE_RELEASE");
  const command = installCommand(release);
  return (
    <Section id="install" tall="[--tall:1300px] lg:[--tall:885px]">
      <div className="grid gap-x-12 gap-y-10 lg:grid-cols-[5fr_8fr] lg:items-center">
        <div className="min-w-0">
          <SectionHead id="install" lines={["The full app,", "on your computer"]}>
            All 50 companies, every annual and quarterly report since 2019, and all 18 metrics. It is
            free, and it can be reached from your own computer only.
          </SectionHead>
          <pre className="mt-8 rounded-window bg-well p-4 font-mono text-caption/6 wrap-anywhere whitespace-pre-wrap">
            <code>{command}</code>
          </pre>
          <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-3">
            <CopyButton text={command} variant="primary" className="h-11 px-5">
              Copy the command
            </CopyButton>
            <SecLink href={`${REPOSITORY}/blob/main/ops/install.sh`} className={cn(ALONE, "text-sm")}>
              Read what it does
            </SecLink>
          </div>
          {isTrial(release) && (
            <p className="mt-3 text-caption text-ink-2">{release} is a trial release.</p>
          )}
          <div className="mt-6 rounded-window bg-film-soft p-4 text-sm md:hidden">
            <p>The app is installed on a computer, not on a phone. Send the link to yourself for later.</p>
            <ShareButton />
          </div>
        </div>
        <figure className="min-w-0">
          {/* Next adds the folder of the site to links, but not to these two addresses. */}
          <video
            controls
            playsInline
            preload="none"
            width={1920}
            height={1080}
            poster="/marketlens/tour.avif"
            src="/marketlens/tour.mp4"
            aria-describedby="tour"
            className="h-auto w-full rounded-window bg-card shadow-window"
          />
          <figcaption id="tour" className="mt-4 max-w-text text-caption text-ink-2">
            One minute with the full app, without sound: the search for a company, the receipt of a
            number, a quarter that is derived, a comparison, the risk factors of a report, the same data
            from the API, and the command that installs it.
          </figcaption>
        </figure>
      </div>
      <dl className="mt-12 grid grid-cols-2 overflow-clip rounded-window border border-line lg:mt-16 lg:grid-cols-4">
        {NEEDS.map(([need, about]) => (
          <div
            key={need}
            className="-mt-px -ml-px border-t border-l border-line px-4 py-5 sm:px-6 lg:py-6"
          >
            <dt className="text-heading font-semibold sm:text-title">{need}</dt>
            <dd className="mt-1 text-caption text-ink-2 sm:text-sm">{about}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}
