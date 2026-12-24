import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Fall, Slide } from "@/showcase/components/drawings/drawing";

const timeOf = (height: number) =>
  Number(/--time:(\d+)ms/.exec(renderToStaticMarkup(<Fall height={height}>{null}</Fall>))?.[1]);

describe("a part that falls", () => {
  it("needs twice the time from four times the height", () => {
    expect(timeOf(16)).toBe(2 * timeOf(4));
  });
});

describe("a part that slides", () => {
  const drawer = { w: 10, d: 10, h: 4 };

  it("comes out of what hides it, and goes in again under the pointer", () => {
    const html = renderToStaticMarkup(
      <Slide from={[-10, 0]} hover={[-10, 0]} within={drawer}>
        <path />
      </Slide>,
    );
    expect(html).toContain("--from:-8.7px -5px;--hover:-8.7px -5px");
    expect(html).toMatch(/clip-path="url\(#(.+?)\)"><clipPath id="\1">/);
  });

  it("stays where it is when no way is given", () => {
    const html = renderToStaticMarkup(<Slide>{null}</Slide>);
    expect(html).toContain('class="slides"');
    expect(html).not.toContain("clip");
  });
});
