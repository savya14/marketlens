/**
 * A field of cells, one for each thing that was counted. The unit is a cell with its gap, and the fields
 * are painted with a pattern, so 1,593 cells are a few short paths and not 1,593 elements.
 */

/** The outline of the cells `from` to `to` (without `to`) in rows of `columns`. */
export function cellsPath(from: number, to: number, columns: number): string {
  if (to <= from) return "";
  const [firstRow, firstColumn] = [Math.floor(from / columns), from % columns];
  const [lastRow, lastColumn] = [Math.floor((to - 1) / columns), ((to - 1) % columns) + 1];
  if (firstRow === lastRow) return rectangle(firstColumn, firstRow, lastColumn, firstRow + 1);
  return [
    rectangle(firstColumn, firstRow, columns, firstRow + 1),
    lastRow > firstRow + 1 ? rectangle(0, firstRow + 1, columns, lastRow) : "",
    rectangle(0, lastRow, lastColumn, lastRow + 1),
  ].join("");
}

const rectangle = (left: number, top: number, right: number, bottom: number) =>
  `M${left} ${top}H${right}V${bottom}H${left}Z`;

export const rowsOf = (count: number, columns: number) => Math.ceil(count / columns);
