import { MarkLegend, ValueCell } from "@/components/financials-table";
import { TextLink } from "@/components/text-link";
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
import { formatDate, unitLabel } from "@/lib/format";
import { columnsOf, valueAt } from "@/lib/periods";

/**
 * Companies down, fiscal periods across. The same fiscal year ends months apart for two companies,
 * so each value carries the day its own period ended.
 */
export function ComparisonTable({ comparison }: { comparison: Schemas["Comparison"] }) {
  const values = comparison.series.map((series) => series.values);
  const columns = columnsOf(values);
  if (columns.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        None of these companies reports {comparison.label.toLowerCase()} as a separate figure.
      </p>
    );
  }
  return (
    <>
      <h2 className="text-lg font-semibold">{comparison.label}</h2>
      <p className="mb-3 text-sm text-muted-foreground">{unitLabel(comparison.unit)}</p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className={FIXED}>Company</TableHead>
            {columns.map((column) => (
              <TableHead key={column.key} numeric>
                {column.label}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {comparison.series.map((series) => (
            <TableRow key={series.ticker}>
              <TableHead scope="row" className={FIXED}>
                <TextLink href={`/companies/${series.ticker}`}>{series.ticker}</TextLink>
                <span className="block text-xs font-normal text-muted-foreground">
                  {series.name}
                </span>
              </TableHead>
              {columns.map((column) => {
                const value = valueAt(series.values, column);
                return (
                  <TableCell key={column.key} numeric>
                    <ValueCell
                      value={value}
                      label={comparison.label}
                      company={series.name ?? series.ticker}
                    />
                    {value && (
                      <span className="block text-xs text-muted-foreground">
                        {formatDate(value.period_end)}
                      </span>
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
