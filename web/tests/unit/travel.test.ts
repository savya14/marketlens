import { describe, expect, it } from "vitest";

import { companyOf, ours, placeOn, seenPart } from "@/lib/travel";

const here = new URL("https://savya14.github.io/marketlens/companies/?sector=energy");
const link = (href: string, more: { target?: string; download?: string } = {}) =>
  ours({ href: new URL(href, here).href, target: "", download: "", ...more }, "/marketlens", here);

describe("a link to another page of this site", () => {
  it("is one below the start of the site", () => {
    expect(link("/marketlens/about/")?.pathname).toBe("/marketlens/about/");
    expect(link("/marketlens")?.pathname).toBe("/marketlens");
  });

  it("is not another project of the same account, which has the same host", () => {
    expect(link("/marketlens-two/")).toBeNull();
    expect(link("/")).toBeNull();
  });

  it("is every page where the site has the host for itself, as the app", () => {
    const at = new URL("http://localhost:3000/");
    expect(ours({ href: "http://localhost:3000/filings", target: "", download: "" }, "", at)?.pathname).toBe("/filings");
  });

  it("is not a place on this page, another site, another tab or a file", () => {
    expect(link("#content")).toBeNull();
    expect(link("/marketlens/companies?sector=energy#q=gas")).toBeNull();
    expect(link("https://www.sec.gov/")).toBeNull();
    expect(link("/marketlens/about/", { target: "_blank" })).toBeNull();
    expect(link("/marketlens/data/NVDA.json", { download: "NVDA.json" })).toBeNull();
  });

  it("is another page when only the question behind it is another one", () => {
    expect(link("/marketlens/companies/?sector=materials")?.search).toBe("?sector=materials");
  });
});

describe("a link to a place on this page", () => {
  const place = (href: string, target = "") => placeOn({ href: new URL(href, here).href, target }, here)?.hash;

  it("has a name behind the address of this page", () => {
    expect(place("#install")).toBe("#install");
    expect(place("/marketlens/companies?sector=energy#install")).toBe("#install");
  });

  it("is not one without a name, on another page, or for another tab", () => {
    expect(place("#")).toBeUndefined();
    expect(place("?sector=energy")).toBeUndefined();
    expect(place("/marketlens/#install")).toBeUndefined();
    expect(place("#install", "_blank")).toBeUndefined();
  });
});

describe("the company of an address", () => {
  it("is what stands after companies", () => {
    expect(companyOf("/marketlens/companies/BRK-B/financials/")).toBe("BRK-B");
    expect(companyOf("/marketlens/companies/")).toBeUndefined();
    expect(companyOf("/filings/0001045810-26-000021")).toBeUndefined();
  });
});

describe("the part of a window that a page grows out of", () => {
  it("ends where the screen ends", () => {
    expect(seenPart({ top: 537, right: 1310, bottom: 1146, left: 130 }, 1440, 781)).toEqual({ top: 537, right: 1310, bottom: 781, left: 130 });
    expect(seenPart({ top: -200, right: 400, bottom: 300, left: -5 }, 375, 812)).toEqual({ top: 0, right: 375, bottom: 300, left: 0 });
  });

  it("is none when the window has been scrolled away, or only a slit of it is left", () => {
    expect(seenPart({ top: -900, right: 1310, bottom: -291, left: 130 }, 1440, 781)).toBeUndefined();
    expect(seenPart({ top: -560, right: 1310, bottom: 49, left: 130 }, 1440, 781)).toBeUndefined();
    expect(seenPart({ top: 760, right: 1310, bottom: 1400, left: 130 }, 1440, 781)).toBeUndefined();
  });
});
