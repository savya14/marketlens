import type { Metadata } from "next";

import { Day } from "@/components/day";
import { Page } from "@/components/page";
import { PageHead } from "@/components/page-head";
import { SecLink, TextLink } from "@/components/text-link";
import { Panel } from "@/components/ui/panel";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ALL_METRICS, METRIC_GROUPS } from "@/lib/metrics";

import { COVERAGE, EVIDENCE, MEASURED_ON, TOTALS } from "../../../lib/measured";
import { described } from "../../../lib/site";

export const metadata: Metadata = described({
  path: "/metrics",
  title: "Metrics",
  description: `The ${ALL_METRICS.length} figures that MarketLens has for a company, each explained in one sentence, and how many of the companies have it.`,
});

const HAVE = new Map(COVERAGE);

/** What each figure means, and how many of the companies have it. */
export default function MetricsPage() {
  return (
    <Page>
      <PageHead title="Metrics">
        {ALL_METRICS.length} figures for each company, taken from the data that it files with its reports.
      </PageHead>
      <Panel aria-label="Metrics" className="overflow-clip">
        <Table className="table-fixed" frameClassName="overflow-visible">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[45%] @2xl/main:w-52">Metric</TableHead>
              <TableHead className="@max-2xl/main:hidden">What it is</TableHead>
              <TableHead className="@2xl/main:w-56">Companies that have it</TableHead>
            </TableRow>
          </TableHeader>
          {METRIC_GROUPS.map(({ name, metrics }) => (
            <TableBody key={name} aria-label={name} className="last:[&>tr:last-child>*]:border-b-0">
              <TableRow className="bg-band">
                <TableCell colSpan={2} className="py-1.5 text-caption font-medium text-ink-2">
                  {name}
                </TableCell>
                {/* Two columns on a phone: a cell over three would add an empty one there. */}
                <TableCell className="@max-2xl/main:hidden" />
              </TableRow>
              {metrics.map(({ metric, label, short, sentence }) => {
                const count = HAVE.get(metric) ?? 0;
                return (
                  <TableRow key={metric}>
                    <TableHead scope="row" className="py-3 align-top text-sm font-medium whitespace-normal text-ink">
                      {label}
                      {/* The name in buttons, charts and cards. */}
                      {short !== label && (
                        <span className="block text-caption font-normal text-ink-2">Short: {short}</span>
                      )}
                      <span className="mt-0.5 block font-normal text-ink-2 @2xl/main:hidden">{sentence}</span>
                    </TableHead>
                    <TableCell className="py-3 align-top whitespace-normal text-ink-2 @max-2xl/main:hidden">
                      {sentence}
                    </TableCell>
                    <TableCell className="py-3 align-top">
                      <span className="flex items-center gap-3">
                        <span className="w-6 text-right">{count}</span>
                        <span aria-hidden className="h-1.5 flex-1 overflow-clip rounded-full bg-well">
                          <span
                            className="block h-full rounded-full bg-film"
                            style={{ width: `${(count / TOTALS.companies) * 100}%` }}
                          />
                        </span>
                      </span>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          ))}
        </Table>
      </Panel>
      <div className="mt-4 max-w-text space-y-2 text-sm text-ink-2">
        <p>
          Counted on <Day>{MEASURED_ON}</Day>, over all reports since 2019. A company that does not report a figure,
          or gives it a name that we do not know yet, has a gap here and never an estimate. So fewer companies can
          have it in the <TextLink href="/dashboard">newest year</TextLink>.
        </p>
        <p>
          <SecLink href={EVIDENCE.metrics}>The names that each figure can have in a filing</SecLink>
        </p>
      </div>
    </Page>
  );
}
