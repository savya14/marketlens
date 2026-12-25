import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowIcon, OutIcon } from "@/components/icons";
import { buttonStyle } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** A link that looks like a button, to a page of this site or to another one. */
export function LinkButton({
  href,
  children,
  className,
}: {
  href: string;
  children: ReactNode;
  className?: string;
}) {
  const look = buttonStyle({ variant: "soft" }, cn("gap-1.5 text-caption", className));
  return /^[/#]/.test(href) ? (
    <Link href={href} prefetch={false} className={look}>
      {children}
      <ArrowIcon />
    </Link>
  ) : (
    <a href={href} target="_blank" rel="noreferrer" className={look}>
      {children}
      <OutIcon />
    </a>
  );
}

/** A number with a drawing that is made of it, what it means, and where it can be seen. */
export function ResultCard({
  drawing,
  number,
  unit,
  label,
  children,
  link,
  className,
}: {
  drawing: ReactNode;
  number: string;
  unit?: string;
  label: string;
  children: ReactNode;
  link: { href: string; text: string };
  className?: string;
}) {
  return (
    <article data-enters className={cn("result", className)}>
      {drawing}
      <div className="result-words">
        <h3 className="text-title tracking-[-0.02em]">
          <span className="text-number font-semibold tracking-[-0.035em]">{number}</span>
          {unit && ` ${unit}`}
          <span className="mt-2.5 block text-base font-medium tracking-normal">{label}</span>
        </h3>
        <p className="mt-1 max-w-[46ch] text-caption text-ink-2">{children}</p>
        <LinkButton href={link.href} className="mt-4">
          {link.text}
        </LinkButton>
      </div>
    </article>
  );
}
