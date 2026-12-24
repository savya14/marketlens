import Link from "next/link";

import { CopyIconButton } from "@/components/copy-button";

import { installCommand, setting } from "../lib/demo";

/** The command that installs the app. The ways into this site, and its search, are in the header. */
export function HeroStart() {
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
        <Link
          href="/#install"
          prefetch={false}
          className="underline decoration-current/45 underline-offset-3 transition-colors hover:decoration-current"
        >
          What it installs
        </Link>
      </p>
    </div>
  );
}
