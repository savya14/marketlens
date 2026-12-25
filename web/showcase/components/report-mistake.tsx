import { SecLink } from "@/components/text-link";

import { reportUrl } from "../lib/site";

/** The way to say that something is wrong. It opens an issue that already names the page. */
export function ReportMistake({ path, company }: { path: string; company?: string }) {
  return (
    <p className="mt-8 text-caption text-ink-2 print:hidden">
      <SecLink href={reportUrl(path, company)}>Report a mistake</SecLink> on GitHub. You need a GitHub account for
      it.
    </p>
  );
}
