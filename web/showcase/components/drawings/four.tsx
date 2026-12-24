import { formatCount } from "@/lib/format";
import { shortLabel } from "@/lib/metrics";

import { line, sheetsOf, silhouette } from "../../lib/iso";
import { COVERAGE, REPORTS, SECTIONS } from "../../lib/measured";
import { Drawing, Piece, Place, plate, Slide, Solid } from "./drawing";

/**
 * A block for each company on a strip for each sector, set down one after the other. The ones that are on this site are
 * blue. The strip of a sector can be pulled out like a drawer.
 */
export function CompaniesDrawing({ sectors }: { sectors: { name: string; companies: number; here: number }[] }) {
  const [side, step, gap] = [10, 14, 15.5];
  /** How many blocks stand before the ones of this row. */
  const before = (row: number) => sectors.slice(0, row).reduce((sum, { companies }) => sum + companies, 0);
  return (
    <Drawing fades size={[288, 172]} origin={[156, 17]}>
      {sectors.map(({ name, companies, here }, row) => (
        <Piece
          key={name}
          name={`${name} · ${companies} ${companies === 1 ? "company" : "companies"}`}
          hit={silhouette({ x: -4, y: row * gap - 2.5, z: -3, w: companies * step + 4, d: side + 5, h: side + 3 })}
          way={[14, 0]}
        >
          <Solid
            block={{ x: -4, y: row * gap - 2.5, z: -3, w: companies * step + 4, d: side + 5, h: 3 }}
          />
          {Array.from({ length: companies }, (_, column) => (
            <Place key={column} after={(before(row) + column) * 18} drop={12}>
              <Solid
                block={{ x: column * step, y: row * gap, w: side, d: side, h: side }}
                top={column < here ? "fill-film-fill" : undefined}
              />
            </Place>
          ))}
        </Piece>
      ))}
    </Drawing>
  );
}

/** How many reports one sheet stands for. */
export const REPORTS_IN_SHEET = 10;

/**
 * Two stacks for each year: the quarterly reports behind, the annual ones in front. They are set down year by year.
 * The stacks of a year can be pulled forward together.
 */
export function ReportsDrawing() {
  const [step, row, wide, deep] = [28, 36, 19, 26];
  const blockOf = (x: number, y: number, count: number) => ({
    x,
    y,
    w: wide,
    d: deep,
    h: Math.round(count / REPORTS_IN_SHEET) * 2.8,
  });
  const stack = (x: number, y: number, count: number, colour?: string) => {
    const sheets = Math.round(count / REPORTS_IN_SHEET);
    const block = blockOf(x, y, count);
    return (
      <>
        <Solid block={block} top={colour} />
        <path d={sheetsOf(block, sheets)} className="stroke-control/70" />
      </>
    );
  };
  return (
    <Drawing fades size={[270, 200]} origin={[64, 48]}>
      <Solid block={plate(REPORTS.length * step - step + wide, row + deep, 10)} />
      {REPORTS.map(({ year, annual, quarterly }, at) => (
        <Piece
          key={year}
          name={`${year} · ${annual} annual and ${quarterly} quarterly reports`}
          hit={silhouette(blockOf(at * step, 0, quarterly)) + silhouette(blockOf(at * step, row, annual))}
          way={[0, 10]}
        >
          <Place after={at * 100}>{stack(at * step, 0, quarterly)}</Place>
          <Place after={at * 100 + 50}>{stack(at * step, row, annual, "fill-film-fill")}</Place>
        </Piece>
      ))}
    </Drawing>
  );
}

/**
 * A column of text for each kind of section, as high as there are many of them. They grow out of the plate one after the
 * other. One can be pulled forward, as a book out of its row.
 */
export function SectionsDrawing() {
  const [step, wide, front, scale] = [28, 21, 34, 0.066];
  /** Lines of different length, the same every time. */
  const lengths = [14, 11, 14, 13, 8, 14, 12, 14, 10, 13];
  return (
    <Drawing fades size={[232, 208]} origin={[46, 86]}>
      <Solid block={plate(SECTIONS.length * step - step + wide, front, 10)} />
      {SECTIONS.map(({ form, item, count }, at) => {
        const block = { x: at * step, y: 0, w: wide, d: front, h: count * scale };
        const lines = Math.floor((block.h - 4) / 4);
        // The one that the card's button opens.
        const chosen = form === "10-K" && item === "Item 1A";
        const text = Array.from({ length: lines }, (_, row) => {
          const [x, z] = [block.x + 3.5, block.h - 4.5 - row * 4];
          return line([x, front, z], [x + (lengths[(row + at) % 10] ?? 14), front, z]);
        });
        return (
          <Piece
            key={form + item}
            name={`${form}, ${item} · ${formatCount(count)} sections`}
            hit={silhouette(block)}
            way={[0, 10]}
          >
            <Slide from={[0, 0, -block.h]} after={at * 110} within={block}>
              <Solid block={block} top={chosen ? "fill-film-fill" : undefined} />
              <path d={text.join("")} className={chosen ? "stroke-film-fill" : "stroke-control/70"} />
            </Slide>
          </Piece>
        );
      })}
    </Drawing>
  );
}

/**
 * A column for each metric, as high as the number of companies that have it. They grow out of the plate one after the
 * other. The ones that every company has are blue.
 */
export function MetricsDrawing({ companies }: { companies: number }) {
  const [columns, side, step] = [6, 17, 26];
  return (
    <Drawing fades size={[236, 190]} origin={[78, 60]}>
      <Solid block={plate(columns * step - step + side, 2 * step + side, 10)} />
      {COVERAGE.map(([metric, count], at) => {
        const [x, y] = [(at % columns) * step, Math.floor(at / columns) * step];
        const all = count === companies;
        const block = { x, y, w: side, d: side, h: count };
        return (
          <Piece
            key={metric}
            name={`${shortLabel(metric)} · ${count} of ${companies} companies`}
            hit={silhouette(block)}
            way={[0, 8]}
          >
            <Slide from={[0, 0, -count]} after={at * 45} within={block}>
              <Solid block={block} top={all ? "fill-film-fill" : undefined} />
            </Slide>
          </Piece>
        );
      })}
    </Drawing>
  );
}
