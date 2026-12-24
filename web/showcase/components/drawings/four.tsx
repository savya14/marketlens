import { line, type Point, sheetsOf } from "../../lib/iso";
import { COVERAGE, REPORTS, SECTIONS } from "../../lib/measured";
import { Drawing, Fall, plate, Slide, Solid } from "./drawing";

/**
 * A block for each company on a strip for each sector. The ones that are on this site are blue. The blocks fall on their
 * strips, and under the pointer the strips move apart, so that the sectors can be counted.
 */
export function CompaniesDrawing({ sectors }: { sectors: { companies: number; here: number }[] }) {
  const [side, step, gap] = [10, 14, 15.5];
  return (
    <Drawing size={[288, 172]} origin={[156, 17]}>
      {sectors.map(({ companies, here }, row) => (
        <Slide key={row} hover={[0, (row - (sectors.length - 1) / 2) * 3]}>
          <Solid
            block={{ x: -4, y: row * gap - 2.5, z: -3, w: companies * step + 4, d: side + 5, h: 3 }}
          />
          <Fall height={16} after={100 + row * 55} bounces>
            {Array.from({ length: companies }, (_, column) => (
              <Solid
                key={column}
                block={{ x: column * step, y: row * gap, w: side, d: side, h: side }}
                top={column < here ? "fill-film-fill" : undefined}
              />
            ))}
          </Fall>
        </Slide>
      ))}
    </Drawing>
  );
}

/** How many reports one sheet stands for. */
export const REPORTS_IN_SHEET = 10;

/**
 * Two stacks for each year: the quarterly reports behind, the annual ones in front. They fall on the plate year by year,
 * and under the pointer the annual ones go to the others of their year.
 */
export function ReportsDrawing() {
  const [step, row, wide, deep] = [28, 36, 19, 26];
  const stack = (x: number, y: number, count: number, colour?: string) => {
    const sheets = Math.round(count / REPORTS_IN_SHEET);
    const block = { x, y, w: wide, d: deep, h: sheets * 2.8 };
    return (
      <>
        <Solid block={block} top={colour} />
        <path d={sheetsOf(block, sheets)} className="stroke-control/70" />
      </>
    );
  };
  return (
    <Drawing size={[270, 200]} origin={[64, 48]}>
      <Solid block={plate(REPORTS.length * step - step + wide, row + deep, 10)} />
      {REPORTS.map(({ year, annual, quarterly }, at) => (
        <g key={year}>
          <Fall height={18} after={100 + at * 80}>
            {stack(at * step, 0, quarterly)}
          </Fall>
          <Slide hover={[0, deep - row]}>
            <Fall height={18} after={180 + at * 80}>
              {stack(at * step, row, annual, "fill-film-fill")}
            </Fall>
          </Slide>
        </g>
      ))}
    </Drawing>
  );
}

/**
 * A column of text for each kind of section, as high as there are many of them. The columns come up out of the plate, and
 * under the pointer the blue one is pulled out of the row, as a book from a shelf.
 */
export function SectionsDrawing() {
  const [step, wide, front, scale] = [28, 21, 34, 0.066];
  /** Lines of different length, the same every time. */
  const lengths = [14, 11, 14, 13, 8, 14, 12, 14, 10, 13];
  return (
    <Drawing size={[232, 208]} origin={[46, 86]}>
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
          <Slide key={form + item} hover={chosen ? [0, 9] : undefined}>
            <Slide from={[0, 0, -block.h]} after={100 + at * 70} within={block}>
              <Solid block={block} top={chosen ? "fill-film-fill" : undefined} />
              <path d={text.join("")} className={chosen ? "stroke-film-fill" : "stroke-control/70"} />
            </Slide>
          </Slide>
        );
      })}
    </Drawing>
  );
}

/**
 * A column for each metric, as high as the number of companies that have it. The columns come up out of the plate, and
 * under the pointer all go back into it but the six that every company has.
 */
export function MetricsDrawing({ companies }: { companies: number }) {
  const [columns, side, step] = [6, 17, 26];
  return (
    <Drawing size={[236, 190]} origin={[78, 60]}>
      <Solid block={plate(columns * step - step + side, 2 * step + side, 10)} />
      {COVERAGE.map(([metric, count], at) => {
        const [x, y] = [(at % columns) * step, Math.floor(at / columns) * step];
        const all = count === companies;
        const block = { x, y, w: side, d: side, h: count };
        const inside: Point = [0, 0, -count];
        return (
          <Slide key={metric} from={inside} hover={all ? undefined : inside} after={100 + at * 35} within={block}>
            <Solid block={block} top={all ? "fill-film-fill" : undefined} />
          </Slide>
        );
      })}
    </Drawing>
  );
}
