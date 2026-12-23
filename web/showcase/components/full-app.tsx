import { CopyButton } from "@/components/copy-button";
import { SecLink } from "@/components/text-link";

import { installCommand, isTrial, REPOSITORY, setting } from "../lib/demo";
import { Section } from "./section";
import { ShareButton } from "./share-button";

const NEEDS = [
  ["macOS or Linux", "on your own computer"],
  ["Docker", "it runs in containers"],
  ["2 GB of memory", "while it runs"],
  ["7 GB of disk", "with the data of 50 companies"],
] as const;

/** How to get all of it. On a phone it can only be passed on to a computer. */
export function FullApp() {
  const release = setting("SHOWCASE_RELEASE");
  const command = installCommand(release);
  return (
    <Section
      id="install"
      title="Get the full app, with all 50 companies"
      lead="It is free, it runs on your own computer, and it can be reached from there only."
      className="bg-band"
    >
      <div className="mt-12 max-w-3xl">
        <pre className="rounded-panel border border-line bg-bg p-4 font-mono text-sm leading-relaxed wrap-anywhere whitespace-pre-wrap sm:p-5">
          <code>{command}</code>
        </pre>
        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
          <CopyButton text={command} variant="primary" className="h-11 px-5">
            Copy the command
          </CopyButton>
          <p className="text-sm text-ink-2">
            {isTrial(release) && `${release} is a trial release. `}
            <SecLink href={`${REPOSITORY}/blob/main/ops/install.sh`}>Read what it does</SecLink>
          </p>
        </div>
        <div className="mt-6 rounded-panel bg-film-soft p-4 text-sm md:hidden">
          <p>The app is installed on a computer, not on a phone. Send the link to yourself for later.</p>
          <ShareButton />
        </div>
      </div>
      <dl className="mt-14 grid grid-cols-2 gap-x-6 gap-y-6 lg:grid-cols-4 lg:gap-x-12">
        {NEEDS.map(([need, about]) => (
          <div key={need} className="border-t border-line pt-4">
            <dt className="font-semibold">{need}</dt>
            <dd className="text-sm text-ink-2">{about}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}
