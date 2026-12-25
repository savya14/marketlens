import { coloursOf } from "@/components/comparison-chart";
import { MarkLegend, ValueCell } from "@/components/financials-table";
import { ROOMY, TextLink } from "@/components/text-link";
import {
  FIXED,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import type { Slots } from "@/lib/compare";
import { digitsOf, formatDate, formatValue, unitLabel } from "@/lib/format";
import { columnsOf, valueAt } from "@/lib/periods";
import { cn } from "@/lib/utils";

/**
 * Companies down, fiscal periods across. The same fiscal year ends months apart for two companies,
 * so each value carries the day its own period ended.
 */
export function ComparisonTable({
  comparison: { label, unit, series },
  slots = {},
  reports,
}: {
  comparison: Schemas["Comparison"];
  slots?: Slots;
  reports?: ReadonlySet<string>;
}) {
  const values = series.map((company) => company.values);
  const columns = columnsOf(values);
  const digits = digitsOf(values.flat());
  return (
    <>
      <Table className="cross-hair">
        <TableHeader>
          <TableRow className="*:h-11">
            <TableHead className={cn(FIXED, "font-normal text-ink-3")}>{unitLabel(unit)}</TableHead>
            {columns.map((column) => (
              <TableHead key={column.key} numeric className="text-ink">
                {column.label}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody className="[&>tr:last-child>*]:border-b-0">
          {series.map(({ ticker, name, values: own }) => (
            <TableRow key={ticker}>
              <TableHead scope="row" className={cn(FIXED, "align-baseline text-sm text-ink")}>
                <span className="flex items-center gap-2">
                  {ticker in slots && (
                    <span className={cn("size-2 shrink-0 rounded-full", coloursOf(slots, ticker).ground)} />
                  )}
                  <TextLink href={`/companies/${ticker}`} className={ROOMY}>{name ?? ticker}</TextLink>
                </span>
                <span className="block text-caption font-normal text-ink-3">{ticker}</span>
              </TableHead>
              {columns.map((column) => {
                const value = valueAt(own, column);
                return (
                  <TableCell key={column.key} numeric>
                    <ValueCell value={value} label={label} company={name ?? ticker} reports={reports}>
                      {value && formatValue(value.value, value.unit, digits)}
                    </ValueCell>
                    {value && (
                      <span className="block text-caption text-ink-2">{formatDate(value.period_end)}</span>
                    )}
                  </TableCell>
                );
              })}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <MarkLegend values={values.flat()} />
    </>
  );
}
