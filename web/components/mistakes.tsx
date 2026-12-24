import type { ReactNode } from "react";

import { SecLink } from "@/components/text-link";
import { Panel, PanelHead } from "@/components/ui/panel";
import { formatDate } from "@/lib/format";
import { GAPS, GAPS_ON } from "@/lib/gaps";

/** What is known to be wrong in the data, as openly as the data itself. `children` is the way to more about it. */
export function Mistakes({ children }: { children?: ReactNode }) {
  return (
    <Panel aria-labelledby="known-mistakes" className="overflow-clip">
      <PanelHead id="known-mistakes" title="Known mistakes">
        {children}
      </PanelHead>
      <p className="border-t border-line px-4 py-3 text-sm text-ink-2">
        These are in the data on {formatDate(GAPS_ON)}, and stay in this list until they are corrected.
      </p>
      <ul className="divide-y divide-line border-t border-line">
        {GAPS.map(({ id, title, where, why, source }) => (
          <li key={id} className="px-4 py-3.5 text-sm">
            <h3 className="font-medium">{title}</h3>
            <p className="text-caption text-ink-3">{where}</p>
            <p className="mt-1.5 text-ink-2">{why}</p>
            <p className="mt-1.5">
              <SecLink href={source.href}>{source.text}</SecLink>
            </p>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
