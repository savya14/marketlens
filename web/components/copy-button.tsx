"use client"; // It writes to the visitor's clipboard.

import { useEffect, useState } from "react";

import { CheckIcon, CopyIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { unpackReceipt } from "@/lib/receipt";
import { toTsv, type TsvRow } from "@/lib/tsv";
import { cn } from "@/lib/utils";

const THANKS_MS = 2_000;

/** Copies a text, and says that it did. `read` is called on the click. */
export function CopyButton({
  text,
  children,
  variant,
  narrow = false,
  className,
}: {
  text: string | (() => string);
  children: string;
  variant?: "primary" | "outline";
  /** Only the picture on the narrowest phones, where there is no room for the words. */
  narrow?: boolean;
  className?: string;
}) {
  const [state, setState] = useState<"ready" | "copied" | "refused">("ready");
  const answer = { ready: "", copied: "Copied", refused: "This browser does not allow it" }[state];

  useEffect(() => {
    if (state !== "copied") return;
    const timer = setTimeout(() => setState("ready"), THANKS_MS);
    return () => clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(typeof text === "string" ? text : text());
      setState("copied");
    } catch {
      setState("refused"); // a page without https has no clipboard
    }
  }

  return (
    <>
      <Button variant={variant} onClick={copy} className={cn("noscript:hidden", className)}>
        {state === "copied" ? <CheckIcon /> : <CopyIcon />}
        <span className={cn(narrow && "max-[23rem]:sr-only")}>{answer || children}</span>
      </Button>
      {/* Not in the button: what is in there is only its name. */}
      <span role="status" className="sr-only">
        {answer}
      </span>
    </>
  );
}

/** Copies the table with this id. Its cells know their exact values and sources already. */
export function CopyTable({ table }: { table: string }) {
  return (
    <CopyButton
      narrow
      text={() => readTable(document.getElementById(table) as HTMLTableElement)}
    >
      Copy the table
    </CopyButton>
  );
}

function readTable(table: HTMLTableElement): string {
  const periods = [...table.querySelectorAll<HTMLElement>("th[data-period]")];
  const rows = [...table.querySelectorAll<HTMLElement>("tr[data-metric]")].map((row): TsvRow => {
    const cells = [...row.querySelectorAll("td")].map((cell) => {
      const link = cell.querySelector<HTMLAnchorElement>("a[data-receipt]");
      return link && unpackReceipt(link.dataset.receipt ?? "", link.href).value;
    });
    return {
      label: row.dataset.metric ?? "",
      unit: cells.find((value) => value !== null)?.unit ?? "",
      cells: cells.map((value) => value && { value: value.value, url: value.source_url }),
    };
  });
  return toTsv(periods.map(({ dataset }) => dataset.period ?? ""), rows);
}
