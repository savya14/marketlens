"use client"; // One scale or one for each company is the reader's choice.

import { useState } from "react";

import { ComparisonChart, coloursOf } from "@/components/comparison-chart";
import { ComparisonTable } from "@/components/comparison-table";
import { PeriodChart } from "@/components/period-chart";
import { Panel, PanelHead } from "@/components/ui/panel";
import { ButtonSegments } from "@/components/ui/segments";
import type { Schemas } from "@/lib/api/client";
import { differMuch, type Slots } from "@/lib/compare";
import { columnsOf } from "@/lib/periods";
import { cn } from "@/lib/utils";

/**
 * A comparison as a chart and as a table. Where one company is so much smaller that its line lies on the
 * axis, the reader can give each company a scale of its own, and is told what that means.
 */
export function ComparisonFigure({
  comparison,
  slots,
  reports,
}: {
  comparison: Schemas["Comparison"];
  slots: Slots;
  reports?: ReadonlySet<string>;
}) {
  const [scales, setScales] = useState<"one" | "own">("one");
  const { label, series } = comparison;
  const withValues = series.filter(({ values }) => values.length > 0);
  const columns = columnsOf(series.map(({ values }) => values));
  const choice = differMuch(series);
  const own = choice && scales === "own";
  return (
    <div className="space-y-6">
      <Panel aria-labelledby="compared">
        <PanelHead id="compared" title={label}>
          {choice && (
            <ButtonSegments
              label="Scale"
              options={{ one: "One scale", own: "A scale for each" }}
              chosen={scales}
              onChoose={setScales}
            />
          )}
        </PanelHead>
        {withValues.length === 0 ? (
          <p className="px-4 pt-1 pb-5 text-sm text-ink-2">
            None of these companies reports {label.toLowerCase()} as a separate figure. Choose another metric.
          </p>
        ) : (
          <figure className="px-4 pt-3 pb-4">
            {own ? (
              <div className="grid gap-x-10 gap-y-8 @xl/main:grid-cols-2 @4xl/main:grid-cols-3">
                {withValues.map(({ ticker, name, values }) => (
                  <div key={ticker}>
                    <p className="mb-3 flex items-center gap-2 text-sm font-medium">
                      <span className={cn("size-2 rounded-full", coloursOf(slots, ticker).ground)} />
                      {ticker}
                      <span className="truncate font-normal text-ink-3">{name}</span>
                    </p>
                    <PeriodChart
                      axis
                      label={label}
                      company={{ ticker, name }}
                      values={values}
                      columns={columns}
                      reports={reports}
                      className="h-32"
                    />
                  </div>
                ))}
              </div>
            ) : (
              <ComparisonChart comparison={comparison} slots={slots} reports={reports} />
            )}
            <figcaption className="mt-4 text-caption text-pretty text-ink-2">
              {own && "Each company has its own scale: compare the shapes, not the heights. "}
              Fiscal years end on different days, so the same year is not the same twelve months. The table has
              the day each one ended.
            </figcaption>
          </figure>
        )}
      </Panel>
      {withValues.length > 0 && (
        <Panel aria-label={`${label} as a table`} className="overflow-clip">
          <ComparisonTable comparison={comparison} slots={slots} reports={reports} />
        </Panel>
      )}
    </div>
  );
}
