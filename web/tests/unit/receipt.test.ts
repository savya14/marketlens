import { describe, expect, it } from "vitest";

import { packReceipt, placeReceipt, receiptOf, roomBeside, sourcesOf, unpackReceipt } from "@/lib/receipt";

import { metricValue } from "./values";

/** The notes of a value's receipt, each as one sentence. */
function notes(changes: Parameters<typeof metricValue>[0]) {
  const receipt = receiptOf({ label: "Revenue", value: metricValue(changes) });
  return receipt.notes.map((note) => `${note.mark ?? "-"} ${note.word}${note.rest}`);
}

describe("the filings behind values, for paper", () => {
  const from = (accession: string, fiscal_year: number) =>
    metricValue({ source_accession: accession, source_url: `https://sec.example/${accession}`, fiscal_year, period_end: `${fiscal_year}-09-27` });

  it("each stand once, the newest first, with all periods that were taken from them", () => {
    expect(sourcesOf([from("a", 2023), from("b", 2025), from("a", 2024), from("b", 2025)])).toEqual([
      { accession: "b", url: "https://sec.example/b", periods: ["FY2025"] },
      { accession: "a", url: "https://sec.example/a", periods: ["FY2024", "FY2023"] },
    ]);
  });

  it("are none without values", () => {
    expect(sourcesOf([])).toEqual([]);
  });
});

describe("the content of a receipt", () => {
  it("has every digit, the period, the concept and the filing of a reported value", () => {
    const value = metricValue();

    expect(receiptOf({ label: "Revenue", value, here: "/filings/1" })).toEqual({
      title: "Revenue, FY2025",
      label: "Revenue",
      company: undefined,
      exact: "130,497,000,000 USD",
      plain: "130497000000",
      period: { name: "Period", text: "Jan 29, 2024 to Jan 26, 2025" },
      concept: "us-gaap:Revenues",
      notes: [{ kind: "reported", word: "Reported", rest: " by the company in this filing." }],
      accession: "0001045810-25-000023",
      url: "https://www.sec.gov/source",
      here: "/filings/1",
    });
  });

  it("gives the day of a balance, which has no beginning", () => {
    const cash = metricValue({ period_start: null, value: "8589000000" });

    expect(receiptOf({ label: "Cash", value: cash }).period).toEqual({
      name: "As of",
      text: "Jan 26, 2025",
    });
  });

  it.each([
    ["Q2", "ytd_difference", "the first two quarters minus the first"],
    ["Q3", "ytd_difference", "the first three quarters minus the first two"],
    ["Q4", "fy_minus_9m", "the fiscal year minus its first three quarters"],
  ] as const)("says how a derived %s was computed, and that it is not in the filing", (period, derivation, how) => {
    expect(notes({ fiscal_period: period, derivation })).toEqual([
      `d Derived: ${how}. The filing has the longer period, not this figure.`,
    ]);
  });

  it("says that a restated value is the later one", () => {
    expect(notes({ restated: true })).toEqual([
      "- Reported by the company in this filing.",
      "r Restated: a later filing changed the value first reported. This is the later value, from that filing.",
    ]);
    // The difference of two figures is no value that anybody reported first.
    expect(notes({ restated: true, derivation: "fy_minus_9m", fiscal_period: "Q4" })[1]).toBe(
      "r Restated: a later filing changed one of the two figures it is computed from.",
    );
  });

  it("says that a year is the sum of its quarters", () => {
    expect(notes({ derivation: "sum_of_quarters", restated: true })).toEqual([
      "d Derived: the sum of its four quarters. The filing has the quarters, not this figure.",
      "r Restated: a later filing changed one of the four figures it is computed from.",
    ]);
  });

  it("says that a share count was filed in thousands or in millions", () => {
    const shares = { unit: "shares", value: "751800000" };

    expect(notes({ ...shares, unit_scale: "1000000" })[1]).toBe(
      "- Scale corrected: the filing's data gives this number in millions but calls it single shares. Here it is in shares.",
    );
    expect(notes({ ...shares, unit_scale: "1000" })[1]).toContain("in thousands");
  });

  it("says that quarters do not add up to a year that was restated only in part", () => {
    expect(notes({ mixed_basis: true })[1]).toMatch(/^m Does not add up: the company later restated only a part/);
  });

  it("says what a split did to the figure in the filing", () => {
    expect(notes({ unit: "USD/shares", value: "0.385", split_factor: "10" })[1]).toBe(
      "- Split-adjusted: the filing's own figure is divided by 10, for stock splits since then.",
    );
    expect(notes({ unit: "shares", value: "25100000000", split_factor: "10" })[1]).toBe(
      "- Split-adjusted: the filing's own figure is multiplied by 10, for stock splits since then.",
    );
  });

  it("gives the day on which shares were counted, if it is another one", () => {
    const shares = { unit: "shares", period_start: null };

    expect(notes({ ...shares, count_date: "2025-02-21" })[1]).toBe(
      "c Counted on another day: these are the shares of Feb 21, 2025, not of the last day of the period.",
    );
    expect(notes({ ...shares, count_date: "2025-01-26" })).toHaveLength(1);
  });

  it("can say all of it at once", () => {
    const all = { derivation: "fy_minus_9m", fiscal_period: "Q4", restated: true, split_factor: "3" } as const;

    expect(notes(all).map((note) => note.split(":")[0])).toEqual([
      "d Derived",
      "r Restated",
      "- Split-adjusted",
    ]);
  });
});

describe("the attribute of a value", () => {
  it("brings the whole subject back, with the address of the link", () => {
    const plain = { label: "Revenue", value: metricValue() };
    const full = {
      label: "Diluted \"earnings\" <per> share",
      company: "NVIDIA CORP",
      here: "/filings/1",
      value: metricValue({
        derivation: "fy_minus_9m",
        fiscal_period: "Q4",
        restated: true,
        split_factor: "10",
        unit_scale: "1000",
        mixed_basis: true,
        period_start: null,
        count_date: "2025-02-21",
        served_from: "FY",
      }),
    };

    for (const subject of [plain, full]) {
      expect(unpackReceipt(packReceipt(subject), subject.value.source_url)).toEqual(subject);
    }
  });

  it("leaves out what is usual, because a page has hundreds of them", () => {
    const packed = packReceipt({ label: "Revenue", value: metricValue() });

    expect(packed).not.toMatch(/restated|split_factor|unit_scale|mixed_basis|derivation|sec\.gov/);
    expect(packed.length).toBeLessThan(260);
  });
});

describe("the place of a receipt", () => {
  const panel = { width: 340, height: 260 };
  const screen = { width: 1440, height: 900 };
  const valueAt = (left: number, top: number) => ({ left, top, width: 60, height: 20 });

  const free = (place: { left: number; top: number }, box: { left: number; top: number; width: number; height: number }) =>
    place.left >= box.left + box.width ||
    place.left + panel.width <= box.left ||
    place.top >= box.top + box.height ||
    place.top + panel.height <= box.top;

  it("is right of the value, then left, then below, then above", () => {
    expect(placeReceipt(valueAt(700, 500), panel, screen)).toEqual({
      left: 768,
      top: 380,
      origin: { x: -38, y: 130 },
    });
    expect(placeReceipt(valueAt(1300, 500), panel, screen)).toMatchObject({ left: 952, top: 380 });
    const phone = { width: 390, height: 800 };
    expect(placeReceipt(valueAt(165, 100), panel, phone).top).toBe(128);
    expect(placeReceipt(valueAt(165, 700), panel, phone).top).toBe(432);
  });

  it("covers neither the name of the row, nor the name of the company, nor the sentences", () => {
    const value = valueAt(700, 200);
    const keep = [
      { left: 64, top: 80, width: 300, height: 40 }, // the name of the company
      { left: 64, top: 180, width: 780, height: 90 }, // the sentence that the value stands in
      { left: 64, top: 300, width: 200, height: 30 }, // the name of a row
    ];
    const place = placeReceipt(value, panel, screen, keep);

    for (const box of [value, ...keep]) expect(free(place, box)).toBe(true);
  });

  it("rather covers the labels of other values than the name of the company or a sentence", () => {
    // The page of a company in a window of 1280 by 720: something is everywhere.
    const value = { left: 590, top: 168, width: 150, height: 30 };
    const name = { left: 284, top: 26, width: 150, height: 40 };
    const sentence = { left: 284, top: 165, width: 780, height: 92 };
    const labels = [284, 604, 924].map((left) => ({ left, top: 390, width: 300, height: 60 }));
    const small = { width: 1280, height: 720 };

    const place = placeReceipt(value, panel, small, [name, sentence], labels);

    for (const box of [value, name, sentence]) expect(free(place, box)).toBe(true);
    expect(labels.some((box) => !free(place, box))).toBe(true);
  });

  it("never covers its value, wherever that is", () => {
    for (const left of [0, 300, 700, 1380]) {
      for (const top of [0, 200, 450, 880]) {
        expect(free(placeReceipt(valueAt(left, top), panel, screen), valueAt(left, top))).toBe(true);
      }
    }
  });

  it("is as wide as the wider side of a value, so that it covers none in the middle of a low window", () => {
    const low = { width: 720, height: 450 };
    for (const value of [
      { left: 251, top: 212, width: 145.6, height: 28 },
      { left: 330.4, top: 212, width: 60, height: 28 },
      { left: 8, top: 212, width: 60, height: 28 },
    ]) {
      const width = roomBeside(value, low);
      const { left } = placeReceipt(value, { width, height: 260 }, low);
      expect(left >= value.left + value.width || left + width <= value.left).toBe(true);
      expect(width).toBeGreaterThan(300);
    }
  });

  it("never leaves the screen, whatever its size", () => {
    for (const size of [screen, { width: 360, height: 640 }, { width: 360, height: 300 }, { width: 800, height: 240 }]) {
      for (const left of [0, size.width / 2, size.width - 60]) {
        for (const top of [0, size.height / 2, size.height - 20]) {
          const place = placeReceipt(valueAt(left, top), panel, size);
          expect(place.left).toBeGreaterThanOrEqual(8);
          expect(place.left + panel.width).toBeLessThanOrEqual(size.width - 8);
          expect(place.top).toBeGreaterThanOrEqual(8);
          if (size.height >= panel.height + 16) {
            expect(place.top + panel.height).toBeLessThanOrEqual(size.height - 8);
          }
        }
      }
    }
  });
});
