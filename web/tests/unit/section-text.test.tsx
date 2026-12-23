import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SectionText } from "@/components/section-text";
import type { Schemas } from "@/lib/api/client";

/** A window of a section of 20 characters. */
function windowAt(offset: number, text: string, next: number | null): Schemas["SectionWindow"] {
  return {
    accession_no: "0001045810-25-000023",
    item_code: "1A",
    section_kind: "risk_factors",
    title: "Risk Factors",
    parse_method: "heading",
    parse_confidence: 1,
    text,
    offset,
    length: text.length,
    total_chars: 20,
    next_offset: next,
    paragraph_starts: offset === 0 ? [0] : [5],
  };
}

const first = windowAt(0, "The first ", 10);
const second = windowAt(10, "line.Next.", null);

describe("SectionText", () => {
  it("offers the rest when it starts with a part", () => {
    const html = renderToStaticMarkup(<SectionText initial={[first]} />);

    expect(html).toContain("Shown so far: 10 of 20 characters.");
    expect(html).toContain("Load more");
  });

  it("joins the windows it starts with, and offers nothing after the last", () => {
    const html = renderToStaticMarkup(<SectionText initial={[first, second]} />);

    expect(html).toContain("<p>The first line.</p><p>Next.</p>");
    expect(html).toContain("End of the section: 20 of 20 characters.");
    expect(html).not.toContain("<button");
  });
});
