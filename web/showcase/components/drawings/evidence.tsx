import type { CSSProperties } from "react";

import type { Block, Point } from "../../lib/iso";
import { area, facesOf, line, onPlane, outline, placed, project, sheetsOf, written } from "../../lib/iso";
import { monthOf } from "../../lib/month";
import { Drawing, Fall, plate, Slide, Solid } from "./drawing";

/** The numbers from 0 up to `count`. */
const each = (count: number) => Array.from({ length: count }, (_, at) => at);

/** How many figures one sheet of the tower stands for. */
export const FIGURES_IN_SHEET = 10_000;

/**
 * A tower of thin sheets. They fall on each other, then one is pulled out between the others, and the callout says which
 * figure is on it. Under the pointer the sheet goes back into the tower.
 */
export function TowerDrawing({ figures, words }: { figures: number; words: string[] }) {
  const sheets = Math.round(figures / FIGURES_IN_SHEET);
  const [wide, deep, thick, bundle] = [92, 120, 3.9, 6];
  // The sheet that is pulled out, from below.
  const chosen = Math.round(sheets * 0.6);
  const out = { x: 46, z: chosen * thick };
  const [fromX, fromY] = project([wide + out.x - 14, 16, out.z + thick]);
  const box = { x: fromX - 4, y: fromY - 118, w: 132, h: 48 };
  const blocks = each(Math.ceil(sheets / bundle)).map((at) => {
    const count = Math.min(bundle, sheets - at * bundle);
    return { count, block: { z: at * bundle * thick, w: wide, d: deep, h: count * thick } };
  });
  const upper = blocks.findIndex(({ count }, at) => at * bundle + count > chosen);
  /** The higher a bundle lies, the more room is below it at first. */
  const heightOf = (at: number) => (at + 1) * 1.8;
  const stack = (from: number, to: number) =>
    blocks.slice(from, to).map(({ count, block }, at) => (
      <Fall key={from + at} height={heightOf(from + at)}>
        <Solid block={block} />
        <path d={sheetsOf(block, count)} className="stroke-control/80" />
      </Fall>
    ));
  const top = sheets * thick;
  return (
    <Drawing size={[340, 404]} origin={[122, 288]}>
      {stack(0, upper)}
      <Fall height={heightOf(upper)}>
        <Slide from={[-out.x, 0]} hover={[-out.x, 0]} after={650}>
          <Solid
            block={{ x: out.x, z: out.z, w: wide, d: deep, h: thick }}
            top="fill-film-fill"
          />
          {/* Rows of a table; one of them is marked. */}
          <path
            d={each(6)
              .map((row) => {
                const x = wide + out.x - 8 - row * 6;
                return line([x, 14, out.z + thick], [x, deep - 14, out.z + thick]);
              })
              .join("")}
            className="stroke-on-film/45"
          />
          <circle cx={fromX} cy={fromY} r="3.2" className="pulse fill-on-film-deep stroke-film-fill" />
        </Slide>
      </Fall>
      {stack(upper, blocks.length)}
      <path
        d={each(9)
          .map((row) => line([14 + row * 8, 14, top], [14 + row * 8, deep - 14 - (row % 3) * 16, top]))
          .join("")}
        className="stroke-control/60"
      />
      <g className="stroke-film-fill">
        <path
          d={`M${fromX} ${fromY}V${box.y + box.h}`}
          strokeDasharray="3 3"
          className="leader"
        />
        <rect x={box.x} y={box.y} width={box.w} height={box.h} rx="6" className="fill-card" strokeDasharray="3 3" />
      </g>
      {words.map((text, at) => (
        <text
          key={text}
          x={box.x + box.w / 2}
          y={box.y + 20 + at * 17}
          textAnchor="middle"
          className={at === 0 ? undefined : "strong"}
        >
          {text}
        </text>
      ))}
    </Drawing>
  );
}

/**
 * A cabinet with a drawer for each hundredth. What was not found is a drawer that stands open, and is empty: it runs out
 * of the front on its rails, and under the pointer it is pushed in again. The front looks to one side or to the other.
 */
export function CabinetDrawing({
  columns,
  open,
  facing,
}: {
  columns: number;
  /** The open drawers, as column and row from the upper left. */
  open: [column: number, row: number][];
  facing: "left" | "right";
}) {
  const rows = 100 / columns;
  const [wide, high] = columns > 10 ? [12, 15] : [15, 13];
  const [deep, margin, pulled] = [46, 5, 24];
  const [length, height] = [columns * wide + 2 * margin, rows * high + 2 * margin];
  /** A point of the front: along it, down on it, and how far before it. */
  const front = (along: number, down: number, before = 0): Point =>
    facing === "left"
      ? [along, deep + before, height - down]
      : [deep + before, length - along, height - down];
  const step = (along: number, down: number): Point =>
    facing === "left" ? [along, 0, -down] : [0, -along, -down];
  const [cell, label] = [
    outline(step(wide - 2.4, 0), step(0, high - 2.4), step(2.4 - wide, 0)),
    outline(step(wide * 0.38, 0), step(0, 2.2), step(-wide * 0.38, 0)),
  ];
  const isOpen = (column: number, row: number) => open.some(([x, y]) => x === column && y === row);
  const corner = (column: number, row: number, along = 0, down = 0) =>
    front(margin + 1.2 + column * wide + along, margin + 1.2 + row * high + down);
  const shut = each(rows * columns)
    .map((at): [number, number] => [at % columns, Math.floor(at / columns)])
    .filter(([column, row]) => !isOpen(column, row));
  const labelAt = ([column, row]: [number, number]) => corner(column, row, wide * 0.24, high * 0.34);
  const body = facing === "left" ? { w: length, d: deep, h: height } : { w: deep, d: length, h: height };
  const [width, depth] = [(length + deep) * 0.866, (length + deep) / 2 + height];
  return (
    <Drawing
      size={[width + 24, depth + 14]}
      origin={[(facing === "left" ? deep : length) * 0.866 + 12, height + 2]}
    >
      <Solid block={body} />
      <path
        d={placed(cell, ...shut.map(([column, row]) => corner(column, row)))}
        className="fill-film-soft stroke-film-fill/55"
      />
      <path d={placed(label, ...shut.map(labelAt))} className="fill-film-fill stroke-none" />
      {open.map(([column, row], at) => {
        const [along, down] = [margin + 1.2 + column * wide, margin + 1.2 + row * high];
        const [w, h] = [wide - 2.4, high - 2.4];
        const drawer: Block =
          facing === "left"
            ? { x: along, y: deep, z: height - down - h, w, d: pulled, h }
            : { x: deep, y: length - along - w, z: height - down - h, w: pulled, d: w, h };
        const { top, left, right } = facesOf(drawer);
        // It is open at the top: a rim all around, and what is inside lies in the shade.
        const [rim, inner] = [1.3, { x: drawer.x ?? 0, y: drawer.y ?? 0, z: height - down }];
        const inside = area(
          [inner.x + rim, inner.y + rim, inner.z],
          [inner.x + drawer.w - rim, inner.y + rim, inner.z],
          [inner.x + drawer.w - rim, inner.y + drawer.d - rim, inner.z],
          [inner.x + rim, inner.y + drawer.d - rim, inner.z],
        );
        const closed: Point = facing === "left" ? [0, -pulled] : [-pulled, 0];
        return (
          <Slide
            key={`${column} ${row}`}
            from={closed}
            hover={closed}
            after={350 + at * 180}
            within={drawer}
          >
            <g className="fill-card stroke-note">
              <path d={left} />
              <path d={right} />
              <path d={top} className="fill-note-soft" />
              <path d={inside} className="fill-note/25 stroke-note/60" />
            </g>
            <path
              d={placed(label, front(along + wide * 0.24, down + high * 0.34, pulled))}
              className="fill-note stroke-none"
            />
          </Slide>
        );
      })}
    </Drawing>
  );
}

/**
 * The way to the target, to scale, and how little of it was needed. Our mark runs from the start to the time that was
 * measured and stops there. Under the pointer it goes back to the start, and the time stays where it was measured.
 */
export function RunwayDrawing({ value, target }: { value: number; target: number }) {
  const [length, wide, high] = [280, 46, 6];
  // It goes uphill to the right: from the front, where y is large, to the back.
  const at = (time: number) => length - (time / target) * length;
  const across = (time: number, from: number, to: number) => line([from, at(time)], [to, at(time)]);
  const tile = 34;
  const middle = wide / 2;
  const [markX, markY] = project([middle, at(value), tile + 6]);
  const box = { x: markX + 26, y: markY - 46, w: 62, h: 28 };
  const start: Point = [0, at(0) - at(value)];
  const run = { from: start, hover: start, after: 300, time: 900 };
  return (
    <Drawing size={[352, 226]} origin={[250, 32]}>
      <Solid block={{ z: -high, w: wide, d: length, h: high }} />
      {/* What was needed. */}
      <Slide {...run} within={{ y: at(value), w: wide, d: length - at(value), h: 0 }}>
        <path
          d={area([0, length], [0, at(value)], [wide, at(value)], [wide, length])}
          className="fill-film-soft stroke-film-fill"
        />
      </Slide>
      <path
        d={each(target / 10 + 1)
          .map((ten) => across(ten * 10, wide, wide - (ten % 5 === 0 ? 10 : 5)))
          .join("")}
        className="stroke-control"
      />
      <path
        d={line([middle, at(value + 12)], [middle, at(target - 6)])}
        strokeDasharray="7 5"
        className="march stroke-control"
      />
      {/* The target: a line across, between two posts. */}
      <path d={area([0, at(target)], [wide, at(target)], [wide, at(target - 5)], [0, at(target - 5)])} className="fill-draw" />
      {each(target / 50 + 1).map((step) => (
        <text key={step} transform={onPlane("uphill", [wide + 13, at(step * 50) + (step ? 12 : 4)])} y="10">
          {step * 50}
        </text>
      ))}
      {/* Our mark stands where the time ends. */}
      <Slide {...run}>
        <g>
          <path
            d={line([middle, at(value)], [middle, at(value), 6])}
            className="stroke-film-fill"
          />
          <g transform={onPlane("right", [middle, at(value) + tile / 2, tile + 6])}>
            <rect width={tile} height={tile} rx={tile * 0.25} className="fill-film-fill stroke-none" />
            <path
              d={`M0 ${tile * 0.28}h${tile * 0.62}M${tile * 0.38} ${tile * 0.72}h${tile * 0.62}`}
              className="stroke-on-film-deep/50"
              strokeWidth="2"
              strokeLinecap="butt"
            />
            <path
              d={`M${tile * 0.19} ${tile * 0.5}h${tile * 0.62}`}
              className="stroke-on-film-deep"
              strokeWidth="4"
              strokeLinecap="butt"
            />
          </g>
        </g>
      </Slide>
      {/* The time stands where it was measured, also while the mark is on its way. */}
      <g className="stroke-film-fill" strokeDasharray="3 3">
        <path d={`M${markX} ${box.y + box.h / 2}V${markY - 4}`} className="leader" />
        <path d={`M${markX} ${box.y + box.h / 2}H${box.x}`} />
        <rect x={box.x} y={box.y} width={box.w} height={box.h} rx="6" className="fill-card" />
      </g>
      <text x={box.x + box.w / 2} y={box.y + 18} textAnchor="middle" className="strong">
        {value} ms
      </text>
    </Drawing>
  );
}

/**
 * A small door for each page that was opened; each one that answered stands open. The doors turn on their hinges, one
 * after the other, and close under the pointer (drawings.css).
 */
export function DoorsDrawing({ pages }: { pages: number }) {
  const rows = 8;
  const columns = Math.ceil(pages / rows);
  const [stepX, stepY, wide, high] = [12.4, 16, 6.6, 12];
  const opening = outline([wide, 0], [0, 0, -high], [-wide, 0]);
  const leaf = `M0 0${outline([0, wide], [0, 0, -high], [0, -wide])}`;
  const places = each(pages).map((at): [number, number] => [at % columns, Math.floor(at / columns)]);
  return (
    <Drawing size={[322, 204]} origin={[126, 22]}>
      <Solid block={plate(columns * stepX - stepX + wide, rows * stepY - stepY + wide, 9)} />
      {/* From the back to the front: a door hides what is behind it. */}
      {each(columns + rows - 1).map((diagonal) => {
        const here = places
          .filter(([column, row]) => column + row === diagonal)
          .map(([column, row]): Point => [column * stepX, row * stepY, high]);
        return (
          <g key={diagonal} className="doors" style={{ "--after": `${diagonal * 28}ms` } as CSSProperties}>
            <path d={placed(opening, ...here)} className="fill-film-fill stroke-film-fill" />
            {here.map((hinge) => (
              <g key={hinge.join()} transform={`translate(${written(hinge)})`}>
                <path d={leaf} className="door fill-card" />
              </g>
            ))}
          </g>
        );
      })}
    </Drawing>
  );
}

/** How many tests one slab stands for. */
export const TESTS_IN_SLAB = 100;

/** Slabs of tests, each with its check mark. They fall on three stacks, and then each stack gets its own mark. */
export function SlabsDrawing({ tests }: { tests: number }) {
  const slabs = Math.floor(tests / TESTS_IN_SLAB);
  const [stacks, side, high, apart] = [3, 56, 12, 64];
  const inStack = Math.ceil(slabs / stacks);
  return (
    <Drawing size={[340, 200]} origin={[170, 118]}>
      {each(stacks).map((stack) => {
        const [x, y] = [(stack - 1) * apart, (1 - stack) * apart];
        const count = Math.min(inStack, slabs - stack * inStack);
        return each(count).map((level) => {
          const z = level * high;
          const [tx, ty] = [x + 8, y + side];
          return (
            <Fall key={`${stack} ${level}`} height={(level + 1) * 2.4} after={stack * 160}>
              <Solid block={{ x, y, z, w: side, d: side, h: high - 1.5 }} />
              <path
                d={line([tx, ty, z + 5.5], [tx + 3.4, ty, z + 3], [tx + 9, ty, z + 8.4])}
                className="stroke-film-fill"
                strokeWidth="1.5"
              />
              {level === count - 1 && (
                <path
                  // It stands upright on the screen, not on the slab.
                  d={line(
                    [x + 13, y + 38, z + high - 1.5],
                    [x + 27, y + 38, z + high - 1.5],
                    [x + 27, y + 11, z + high - 1.5],
                  )}
                  pathLength="1"
                  className="sweep stroke-film-fill"
                  strokeWidth="5"
                />
              )}
            </Fall>
          );
        });
      })}
    </Drawing>
  );
}

/**
 * The sheet of a calendar with the days that have passed. The mark of the day slides along its week, as on a calendar on
 * the wall. Under the pointer it goes back to the day before.
 */
export function CalendarDrawing({ date }: { date: string }) {
  const { name, days, weeks } = monthOf(date);
  const today = Number(date.slice(8, 10));
  const [wide, high, head, fold] = [24, 20, 30, 6];
  const [width, depth] = [7 * wide, head + weeks * high];
  const corner = (column: number, row: number): Point => [column * wide, head + row * high];
  const cell = outline([wide, 0], [0, high], [-wide, 0]);
  const chosen = days.find(({ day }) => day === today);
  const [x, y] = chosen ? corner(chosen.column, chosen.row) : [0, 0];
  return (
    <Drawing size={[(width + depth) * 0.866 + 16, (width + depth) / 2 + 24]} origin={[depth * 0.866 + 8, 10]}>
      <Solid block={{ z: -9, w: width, d: depth, h: 9 }} />
      <path d={sheetsOf({ z: -9, w: width, d: depth, h: 9 }, 4)} className="stroke-control/70" />
      <path d={area([0, 0], [width, 0], [width, head], [0, head])} className="fill-well" />
      <text transform={onPlane("downhill", [10, 8])} y="11" className="strong">
        {name}
      </text>
      {each(weeks).map((week) => {
        const here = days.filter(({ row }) => row === week);
        return (
          <g key={week}>
            <path
              d={placed(cell, ...here.map(({ column, row }) => corner(column, row)))}
              className="stroke-line"
            />
            <path
              d={placed(cell, ...here.filter(({ day }) => day < today).map(({ column, row }) => corner(column, row)))}
              className="fill-film-soft stroke-card"
            />
            {here.map(({ day, column, row }) => (
              <text
                key={day}
                transform={onPlane("downhill", [column * wide + wide / 2, head + row * high])}
                y="14"
                textAnchor="middle"
              >
                {day}
              </text>
            ))}
          </g>
        );
      })}
      {chosen && (
        <Slide
          from={[-chosen.column * wide, 0]}
          hover={chosen.column > 0 ? [-wide, 0] : undefined}
          after={300}
          time={1000}
        >
          <g>
            {/* The day without its corner, and the corner folded over it. */}
            <path
              d={area([x, y], [x + wide, y], [x + wide, y + high - fold], [x + wide - fold, y + high], [x, y + high])}
              className="fill-film-fill"
            />
            <path
              d={area([x + wide, y + high - fold], [x + wide - fold, y + high], [x + wide - fold, y + high - fold, 1])}
              className="fill-card"
            />
            <text
              transform={onPlane("downhill", [x + wide / 2 - 1, y])}
              y="12"
              textAnchor="middle"
              className="on-film"
            >
              {today}
            </text>
          </g>
        </Slide>
      )}
    </Drawing>
  );
}
