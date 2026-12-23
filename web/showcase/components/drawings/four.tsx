import { line, sheetsOf } from "../../lib/iso";
import { COVERAGE, REPORTS, SECTIONS } from "../../lib/measured";
import { Drawing, Part, plate, Solid } from "./drawing";

/** A block for each company on a strip for each sector. The ones that are on this site are blue. */
export function CompaniesDrawing({ sectors }: { sectors: { companies: number; here: number }[] }) {
  const [side, step, gap] = [10, 14, 15.5];
  return (
    <Drawing size={[288, 172]} origin={[156, 17]}>
      {sectors.map(({ companies, here }, row) => (
        <Part key={row} at={row} how="drop">
          <Solid
            block={{ x: -4, y: row * gap - 2.5, z: -3, w: companies * step + 4, d: side + 5, h: 3 }}
          />
          {Array.from({ length: companies }, (_, column) => {
            const block = { x: column * step, y: row * gap, w: side, d: side, h: side };
            return column < here ? (
              <g key={column} className="lift">
                <Solid block={block} top="fill-film-fill" />
              </g>
            ) : (
              <Solid key={column} block={block} />
            );
          })}
        </Part>
      ))}
    </Drawing>
  );
}

/** How many reports one sheet stands for. */
export const REPORTS_IN_SHEET = 10;

/** Two stacks for each year: the quarterly reports behind, the annual ones in front. */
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
          <Part at={at * 2} how="drop">
            {stack(at * step, 0, quarterly)}
          </Part>
          <Part at={at * 2 + 1} how="drop">
            <g className="lift">{stack(at * step, row, annual, "fill-film-fill")}</g>
          </Part>
        </g>
      ))}
    </Drawing>
  );
}

/** A column of text for each kind of section, as high as there are many of them. */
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
          <Part key={form + item} at={at} how="drop">
            <g className={chosen ? "lift" : undefined}>
              <Solid block={block} top={chosen ? "fill-film-fill" : undefined} />
              <path d={text.join("")} className={chosen ? "stroke-film-fill" : "stroke-control/70"} />
            </g>
          </Part>
        );
      })}
    </Drawing>
  );
}

/** A column for each metric, as high as the number of companies that have it. */
export function MetricsDrawing({ companies }: { companies: number }) {
  const [columns, side, step] = [6, 17, 26];
  return (
    <Drawing size={[236, 190]} origin={[78, 60]}>
      <Solid block={plate(columns * step - step + side, 2 * step + side, 10)} />
      {COVERAGE.map(([metric, count], at) => {
        const [x, y] = [(at % columns) * step, Math.floor(at / columns) * step];
        const all = count === companies;
        return (
          <Part key={metric} at={at} how="drop">
            <g className={all ? "lift" : undefined}>
              <Solid
                block={{ x, y, w: side, d: side, h: count }}
                top={all ? "fill-film-fill" : undefined}
              />
            </g>
          </Part>
        );
      })}
    </Drawing>
  );
}
