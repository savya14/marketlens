import { CopyButton } from "@/components/copy-button";

import { installCommand, isTrial, setting } from "../lib/demo";
import { Section, SectionHead } from "./section";
import { SquareLink } from "./square-link";
import { Tour } from "./tour";

/** What the app has that this site has not, the command, and what it looks like. The rest is on /install. */
export function FullApp() {
  const release = setting("SHOWCASE_RELEASE");
  const command = installCommand(release);
  return (
    <Section id="install" tall="[--tall:881px] md:[--tall:991px] lg:[--tall:692px]">
      <div className="grid gap-x-12 gap-y-10 lg:grid-cols-[5fr_8fr] lg:items-center">
        <div className="min-w-0">
          <SectionHead id="install" lines={["The full app,", "on your computer"]}>
            This site has the newest reports. The app has every annual and quarterly report since 2019, on
            your own computer, and it is free.
          </SectionHead>
          <pre className="mt-8 rounded-window bg-well p-4 font-mono text-caption/6 wrap-anywhere whitespace-pre-wrap">
            <code>{command}</code>
          </pre>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <CopyButton text={command} variant="primary" className="h-10 px-4 pointer-coarse:h-11">
              Copy the command
            </CopyButton>
            <SquareLink href="/install">All about installing</SquareLink>
          </div>
          {isTrial(release) && (
            <p className="mt-3 text-caption text-ink-2">{release} is a trial release.</p>
          )}
        </div>
        <Tour id="tour" />
      </div>
    </Section>
  );
}
