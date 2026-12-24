import Link from "next/link";

import { CopyIconButton } from "@/components/copy-button";
import { ArrowIcon } from "@/components/icons";
import { buttonStyle } from "@/components/ui/button";

import { installCommand, setting } from "../lib/demo";

const LINK = "underline decoration-current/45 underline-offset-3 transition-colors hover:decoration-current";

/** The two ways to begin: the command that installs the app, and the dashboard here. The search is in the header. */
export function HeroStart({ companies }: { companies: number }) {
  const command = installCommand(setting("SHOWCASE_RELEASE"));
  return (
    <div className="mx-auto w-full max-w-135">
      <div className="hero-pill flex h-13 items-center gap-2.5 rounded-panel pr-1.5 pl-5 text-left font-mono text-caption font-medium text-ink">
        <span aria-hidden className="text-film">
          $
        </span>
        {/* Its end is cut off here; the whole one is where the note leads. */}
        <code className="hero-command min-w-0 flex-1 overflow-hidden whitespace-nowrap select-all">{command}</code>
        <CopyIconButton text={command} label="Copy the command" className="size-10 noscript:hidden [&>svg]:size-5" />
      </div>
      <p className="hero-note mt-4 text-sm">
        For macOS and Linux, with Docker.{" "}
        <Link href="/#install" prefetch={false} className={LINK}>
          What it installs
        </Link>
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-x-6 gap-y-3">
        <Link href="/dashboard" prefetch={false} className={buttonStyle({ size: "large" }, "hero-button gap-2.5")}>
          Open the dashboard
          <ArrowIcon />
        </Link>
        <Link href="/companies" prefetch={false} className={`hero-note inline-flex min-h-11 items-center text-sm ${LINK}`}>
          See all {companies} companies
        </Link>
      </div>
    </div>
  );
}
