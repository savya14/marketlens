import { type CSSProperties, useId } from "react";

import { formatCount, formatDate } from "@/lib/format";

import type { Block, Point } from "../../lib/iso";
import { area, facesOf, line, onPlane, outline, placed, project, sheetsOf, shift, silhouette, written } from "../../lib/iso";
import { monthOf } from "../../lib/month";
import { Drawing, Move, Piece, Place, plate, Pulse, Slide, Solid } from "./drawing";

/** The numbers from 0 up to `count`. */
const each = (count: number) => Array.from({ length: count }, (_, at) => at);

/** How many figures one sheet of the tower stands for. */
export const FIGURES_IN_SHEET = 10_000;

/**
 * A tower of thin sheets, built from below. Then one is pulled out between the others, and the callout says which figure
 * is on it. Every bundle can be pulled out a little, and goes back between the others.
 */
export function TowerDrawing({ figures, words }: { figures: number; words: string[] }) {
  const sheets = Math.round(figures / FIGURES_IN_SHEET);
  const [wide, deep, thick, bundle] = [92, 120, 3.9, 6];
  // The sheet that is pulled out, from below, and how much further it comes when it is pointed at.
  const chosen = Math.round(sheets * 0.6);
  const [out, further] = [{ x: 46, z: chosen * thick }, 12];
  const [fromX, fromY] = project([wide + out.x - 14, 16, out.z + thick]);
  const box = { x: fromX - 14, y: fromY - 134, w: 150, h: 68 };
  const blocks = each(Math.ceil(sheets / bundle)).map((at) => {
    const count = Math.min(bundle, sheets - at * bundle);
    const first = at * bundle;
    // The number of sheets is rounded, so the last bundle ends with the last figure.
    const last = first + count === sheets ? figures : (first + count) * FIGURES_IN_SHEET;
    return {
      count,
      name: `Figures ${formatCount(first * FIGURES_IN_SHEET + 1)} to ${formatCount(last)}`,
      hasSheet: chosen >= first && chosen < first + count,
      block: { z: first * thick, w: wide, d: deep, h: count * thick },
    };
  });
  const built = blocks.length * 50;
  const top = sheets * thick;
  const one = { name: `One of ${formatCount(figures)} figures`, group: "sheet" };
  return (
    <Drawing size={[340, 404]} origin={[122, 288]}>
      {blocks.map(({ count, name, hasSheet, block }, at) => (
        <Piece key={at} {...(hasSheet ? one : { name, way: [16, 0] })} hit={silhouette(block)}>
          <Place after={at * 50}>
            <Solid block={block} />
            <path d={sheetsOf(block, count)} className="stroke-control/80" />
            {at === blocks.length - 1 && (
              <path
                d={each(9)
                  .map((row) => line([14 + row * 8, 14, top], [14 + row * 8, deep - 14 - (row % 3) * 16, top]))
                  .join("")}
                className="stroke-control/60"
              />
            )}
          </Place>
        </Piece>
      ))}
      {/* Only what is outside of the tower is drawn: it lies before everything else there. */}
      <Piece {...one} hit={silhouette({ x: wide, z: out.z, w: out.x, d: deep, h: thick })}>
        <Place after={built + 200} drop={0}>
          <Slide
            from={[-out.x, 0]}
            after={built + 300}
            within={{ x: wide, z: out.z, w: out.x + further, d: deep, h: thick }}
          >
            <Move way={[further, 0]}>
              <Solid block={{ x: out.x, z: out.z, w: wide, d: deep, h: thick }} top="fill-film-fill" />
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
              <circle cx={fromX} cy={fromY} r="3.2" className="fill-on-film-deep stroke-film-fill" />
            </Move>
          </Slide>
        </Place>
      </Piece>
      <Piece {...one} way={[further, 0]} hit={`M${box.x} ${box.y}h${box.w}v${box.h}h${-box.w}z`}>
        <Place after={built + 750} drop={0}>
          <Pulse at={[fromX, fromY]} className="stroke-film-fill" />
          <g className="march stroke-film-fill" strokeDasharray="3 3">
            <path d={`M${fromX} ${fromY}V${box.y + box.h}`} />
            <rect x={box.x} y={box.y} width={box.w} height={box.h} rx="6" className="fill-card" />
          </g>
          {words.map((text, at) => (
            <text
              key={text}
              x={box.x + box.w / 2}
              y={box.y + [19, 39, 56][at]!}
              textAnchor="middle"
              className={at === 1 ? "strong large" : undefined}
            >
              {text}
            </text>
          ))}
        </Place>
      </Piece>
    </Drawing>
  );
}

/**
 * A cabinet with a drawer for each hundredth. They are filled one column after the other. What was not found is a drawer
 * that runs out of the front on its rails, and is empty. Every other one runs out too when it is pointed at, and goes
 * back. The front looks to one side or to the other.
 */
export function CabinetDrawing({
  columns,
  open,
  facing,
  found,
  missing,
}: {
  columns: number;
  /** The open drawers, as column and row from the upper left. */
  open: [column: number, row: number][];
  facing: "left" | "right";
  /** What the full drawers stand for, and the open ones. */
  found: string;
  missing: string;
}) {
  const id = useId();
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
  const openAt = (column: number, row: number) => open.findIndex(([x, y]) => x === column && y === row);
  const corner = (column: number, row: number, along = 0, down = 0, before = 0) =>
    front(margin + 1.2 + column * wide + along, margin + 1.2 + row * high + down, before);
  const labelAt = (column: number, row: number, before = 0) =>
    corner(column, row, wide * 0.24, high * 0.34, before);
  // The one that lies nearer comes later: it may hide a part of the ones before it.
  const drawers = each(rows * columns).map((at): [number, number] => {
    const column = at % columns;
    return [facing === "left" ? column : columns - 1 - column, rows - 1 - Math.floor(at / columns)];
  });
  const shut = drawers.filter(([column, row]) => openAt(column, row) < 0);

  /** The room of a drawer that is pulled out, and its faces. It is open at the top: a rim, and what is inside. */
  const drawerAt = (column: number, row: number) => {
    const [along, down] = [margin + 1.2 + column * wide, margin + 1.2 + row * high];
    const [w, h] = [wide - 2.4, high - 2.4];
    const block: Block =
      facing === "left"
        ? { x: along, y: deep, z: height - down - h, w, d: pulled, h }
        : { x: deep, y: length - along - w, z: height - down - h, w: pulled, d: w, h };
    const [rim, x, y, z] = [1.3, block.x ?? 0, block.y ?? 0, height - down];
    const inside = area(
      [x + rim, y + rim, z],
      [x + block.w - rim, y + rim, z],
      [x + block.w - rim, y + block.d - rim, z],
      [x + rim, y + block.d - rim, z],
    );
    return { block, ...facesOf(block), inside };
  };
  const closed: Point = facing === "left" ? [0, -pulled] : [-pulled, 0];
  const first = drawerAt(0, 0);
  const body = facing === "left" ? { w: length, d: deep, h: height } : { w: deep, d: length, h: height };
  const [width, depth] = [(length + deep) * 0.866, (length + deep) / 2 + height];
  const lastOpen = open.at(-1);
  return (
    <Drawing
      size={[width + 24, depth + 14]}
      origin={[(facing === "left" ? deep : length) * 0.866 + 12, height + 2]}
    >
      <defs>
        {/* The full drawer at the upper left, pulled out; all others are the same one at another place. */}
        <clipPath id={`${id}-room`}>
          <path d={silhouette(first.block)} />
        </clipPath>
        <g id={`${id}-drawer`}>
          <g className="fill-film-soft stroke-film-fill">
            <path d={first.left} />
            <path d={first.right} />
            <path d={first.top} className="fill-card" />
            <path d={first.inside} className="fill-film-fill/70 stroke-film-fill/60" />
          </g>
          <path d={placed(label, labelAt(0, 0, pulled))} className="fill-film-fill stroke-none" />
        </g>
      </defs>
      <Solid block={body} />
      <path
        d={placed(cell, ...shut.map(([column, row]) => corner(column, row)))}
        className="stroke-control/50"
      />
      {each(columns).map((column) => {
        const filled = shut.filter(([x]) => x === column);
        return (
          <Place key={column} after={(column / columns) * 700} drop={0}>
            <path
              d={placed(cell, ...filled.map(([x, y]) => corner(x, y)))}
              className="fill-film-soft stroke-film-fill/55"
            />
            <path d={placed(label, ...filled.map(([x, y]) => labelAt(x, y)))} className="fill-film-fill stroke-none" />
          </Place>
        );
      })}
      {drawers.map(([column, row]) => {
        const at = openAt(column, row);
        if (at < 0)
          return (
            <g
              key={`${column} ${row}`}
              data-name={found}
              transform={`translate(${written(step(column * wide, row * high))})`}
            >
              <path className="hit" d={placed(cell, corner(0, 0))} />
              <g clipPath={`url(#${id}-room)`}>
                <use href={`#${id}-drawer`} className="drawer" style={{ "--shut": shift(closed) } as CSSProperties} />
              </g>
            </g>
          );
        const { block, top, left, right, inside } = drawerAt(column, row);
        return (
          <Piece key={`${column} ${row}`} name={missing} hit={silhouette(block)}>
            <Slide from={closed} after={850 + at * 150} within={block}>
              <g className="fill-card stroke-note">
                <path d={left} />
                <path d={right} />
                <path d={top} className="fill-note-soft" />
                <path d={inside} className="fill-note/25 stroke-note/60" />
              </g>
              <path d={placed(label, labelAt(column, row, pulled))} className="fill-note stroke-none" />
            </Slide>
          </Piece>
        );
      })}
      {lastOpen && (
        <Place after={1500} drop={0}>
          <Pulse at={project(corner(...lastOpen, wide / 2 - 1.2, high / 2 - 1.2, pulled))} className="stroke-note" />
        </Place>
      )}
    </Drawing>
  );
}

/**
 * The way to the target, to scale, and how little of it was needed. Our mark runs from the start to the time that was
 * measured and stops there, and then the time is written at it. When it is pointed at, the mark runs once more.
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
  const run = { from: start, after: 250, time: 900 };
  const again = { "--from": shift(start) } as CSSProperties;
  return (
    <Drawing size={[352, 226]} origin={[250, 32]}>
      <g data-name={`${value} ms, and the target was ${target} ms`}>
        <path className="hit" d={silhouette({ z: -high, w: wide, d: length, h: high + tile })} />
        <Solid block={{ z: -high, w: wide, d: length, h: high }} />
        {/* What was needed. */}
        <Slide {...run} within={{ y: at(value), w: wide, d: length - at(value), h: 0 }}>
          <path
            d={area([0, length], [0, at(value)], [wide, at(value)], [wide, length])}
            className="again fill-film-soft stroke-film-fill"
            style={again}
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
          strokeDasharray="6 6"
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
          <g className="again" style={again}>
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
        <Place after={900} drop={0}>
          <g className="march stroke-film-fill" strokeDasharray="3 3">
            <path d={`M${markX} ${markY - 4}V${box.y + box.h / 2}H${box.x}`} />
            <rect x={box.x} y={box.y} width={box.w} height={box.h} rx="6" className="fill-card" />
          </g>
          <text x={box.x + box.w / 2} y={box.y + 18} textAnchor="middle" className="strong">
            {value} ms
          </text>
        </Place>
      </g>
    </Drawing>
  );
}

/**
 * A small door for each page that was opened; each one that answered stands open. The doors turn on their hinges, one
 * after the other (drawings.css). The one that is pointed at falls to, and opens again.
 */
export function DoorsDrawing({ pages }: { pages: number }) {
  const rows = 8;
  const columns = Math.ceil(pages / rows);
  const [stepX, stepY, wide, high] = [12.4, 16, 6.6, 12];
  const opening = outline([wide, 0], [0, 0, -high], [-wide, 0]);
  const leaf = `M0 0${outline([0, wide], [0, 0, -high], [0, -wide])}`;
  const places = each(pages).map((at): [number, number, number] => [at % columns, Math.floor(at / columns), at + 1]);
  return (
    <Drawing size={[322, 204]} origin={[126, 22]}>
      <Solid block={plate(columns * stepX - stepX + wide, rows * stepY - stepY + wide, 9)} />
      {/* From the back to the front: a door hides what is behind it. */}
      {each(columns + rows - 1).map((diagonal) => {
        const here = places
          .filter(([column, row]) => column + row === diagonal)
          .map(([column, row, page]) => ({ page, hinge: [column * stepX, row * stepY, high] as Point }));
        return (
          <g key={diagonal} className="doors" style={{ "--after": `${diagonal * 28}ms` } as CSSProperties}>
            <path d={placed(opening, ...here.map(({ hinge }) => hinge))} className="fill-film-fill stroke-film-fill" />
            {here.map(({ page, hinge }) => (
              <g key={page} data-name={`Page ${page} of ${pages} · it answered`} transform={`translate(${written(hinge)})`}>
                <path d={`M0 0${opening}${leaf}`} className="hit" />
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

/** Slabs of tests, each with its check mark: three stacks, built from below. At last each stack gets its own mark.
 * A slab can be pulled out, and goes back into its stack. */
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
          const block = { x, y, z, w: side, d: side, h: high - 1.5 };
          const last = (stack * inStack + level + 1) * TESTS_IN_SLAB;
          return (
            <Piece
              key={`${stack} ${level}`}
              name={`Tests ${formatCount(last - TESTS_IN_SLAB + 1)} to ${formatCount(last)} · passed`}
              hit={silhouette(block)}
              way={[16, 0]}
            >
              <Place after={level * 70 + stack * 100}>
                <Solid block={block} />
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
                    style={{ "--after": `${950 + stack * 100}ms` } as CSSProperties}
                  />
                )}
              </Place>
            </Piece>
          );
        });
      })}
    </Drawing>
  );
}

/**
 * The sheet of a calendar with the days that have passed. The mark of the day slides along its week to today, as on a
 * calendar on the wall.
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
          </g>
        );
      })}
      {/* After all weeks, or the next one would cover the frame of a day. */}
      {days.map(({ day, column, row }) => (
        <g key={day} data-name={formatDate(`${date.slice(0, 8)}${String(day).padStart(2, "0")}`)}>
          <path className="hit day" d={placed(cell, corner(column, row))} />
          <text
            transform={onPlane("downhill", [column * wide + wide / 2, head + row * high])}
            y="14"
            textAnchor="middle"
          >
            {day}
          </text>
        </g>
      ))}
      {chosen && (
        <Slide from={[-chosen.column * wide, 0]} after={300} time={900}>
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
