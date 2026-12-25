import { area, line, onPlane, silhouette } from "../../lib/iso";
import { Drawing, Piece, Place, plate, Slide, Solid } from "./drawing";

export type Tower = { key: string; short: string; name: string; size: number };

/** The highest tower, in units of the drawing. */
const HIGHEST = 150;

/**
 * A tower for each company or year, as high as its value, the largest first. The lines around the towers have the same
 * distance on all of them (`every`), so that they can be compared like floors. What is below zero has no tower: it is an
 * empty place.
 */
export function SkylineDrawing({ towers, every }: { towers: Tower[]; every: number }) {
  const [side, step, margin] = [26, 37, 10];
  // As much room in front of the towers as the longest name needs.
  const front = 18 + 8 * Math.max(...towers.map(({ short }) => short.length), 0);
  const most = Math.max(...towers.map(({ size }) => size), 0);
  const scale = most > 0 ? HIGHEST / most : 0;
  const long = towers.length * step - step + side;
  // The plate, with the names in front of the towers.
  const ground = { ...plate(long, side, margin), d: side + 2 * margin + front };
  const [left, right] = [(side + margin + front) * 0.866 + 6, (long + 2 * margin) * 0.866 + 6];
  const below = (long + side + 2 * margin + front) / 2 + 10;
  return (
    <Drawing fades size={[left + right, HIGHEST + below + 8]} origin={[left, HIGHEST + 6]}>
      <Solid block={ground} />
      {towers.map(({ key, short, name, size }, at) => {
        const x = at * step;
        const height = Math.max(size * scale, 1.5);
        const block = { x, w: side, d: side, h: height };
        const floors = size > 0 ? Math.floor((size * scale - 0.5) / (every * scale)) : 0;
        return (
          <Piece key={key} name={name} group={key} hit={silhouette(block)} way={[0, 9]}>
            {size > 0 ? (
              <Slide from={[0, 0, -height]} after={at * 70} time={800} within={block}>
                <Solid block={block} top="fill-film-fill" />
                <path
                  d={Array.from({ length: floors }, (_, floor) => {
                    const z = (floor + 1) * every * scale;
                    return line([x, side, z], [x + side, side, z], [x + side, 0, z]);
                  }).join("")}
                  className="stroke-control/80"
                />
              </Slide>
            ) : (
              <path d={area([x, 0], [x + side, 0], [x + side, side], [x, side])} strokeDasharray="3 3" className="stroke-control" />
            )}
            <Place after={at * 70 + 200} drop={0}>
              <text transform={onPlane("uphill", [x + side / 2 - 6, side + front - 4])} y="10" className="strong">
                {short}
              </text>
            </Place>
          </Piece>
        );
      })}
    </Drawing>
  );
}
