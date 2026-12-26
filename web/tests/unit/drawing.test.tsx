import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Place, Slide } from "@/showcase/components/drawings/drawing";
import { SlabsDrawing, TowerDrawing } from "@/showcase/components/drawings/evidence";
import { mayBegin } from "@/showcase/lib/enter";

/** When each piece of a drawing begins, in the order in which they are drawn. */
const beginnings = (html: string) => [...html.matchAll(/class="placed" style="--after:(\d+)ms/g)].map(([, ms]) => Number(ms));

describe("a piece that is set down", () => {
  it("comes from above, and a label only appears", () => {
    expect(renderToStaticMarkup(<Place after={50}>{null}</Place>)).toContain("--after:50ms;--drop:18px");
    expect(renderToStaticMarkup(<Place after={50} drop={0}>{null}</Place>)).toContain("--drop:0px");
  });

  it("comes after the ones below it, and the callout of the tower comes last", () => {
    const html = renderToStaticMarkup(<TowerDrawing figures={721_276} words={["name", "1"]} />);
    const all = beginnings(html);
    expect(all.length).toBeGreaterThan(10);
    expect(all).toEqual([...all].sort((a, b) => a - b));
    const sheet = Number(/class="slides" style="[^"]*--after:(\d+)ms/.exec(html)?.[1]);
    expect(sheet).toBeGreaterThan(all.at(-2)!);
    expect(sheet).toBeLessThan(all.at(-1)!);
  });

  it("says which figures lie in it, up to the last one", () => {
    const html = renderToStaticMarkup(<TowerDrawing figures={721_276} words={[]} />);
    const names = [...html.matchAll(/data-name="Figures ([\d,]+) to ([\d,]+)"/g)].map(([, first, last]) => [first, last]);
    expect(names[0]).toEqual(["1", "60,000"]);
    expect(names.at(-1)).toEqual(["660,001", "721,276"]);
  });

  it("is ready within two seconds", () => {
    for (const html of [
      renderToStaticMarkup(<TowerDrawing figures={721_276} words={[]} />),
      renderToStaticMarkup(<SlabsDrawing tests={2_681} />),
    ])
      expect(Math.max(...beginnings(html)) + 420).toBeLessThan(2000);
  });
});

describe("a part that slides", () => {
  it("comes along its edge out of what hides it", () => {
    const html = renderToStaticMarkup(
      <Slide from={[-10, 0]} within={{ w: 10, d: 10, h: 4 }}>
        <path />
      </Slide>,
    );
    expect(html).toContain("--from:-8.7px -5px");
    expect(html).toMatch(/clip-path="url\(#(.+?)\)"><clipPath id="\1">/);
  });
});

describe("the beginning of a drawing", () => {
  it("waits for half of its card, or for half of the window if the card is higher", () => {
    expect(mayBegin(100, 400, 800)).toBe(false);
    expect(mayBegin(200, 400, 800)).toBe(true);
    expect(mayBegin(400, 2000, 800)).toBe(true);
  });
});
