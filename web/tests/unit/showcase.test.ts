import { beforeEach, describe, expect, it, vi } from "vitest";

import { dataLine, installCommand, wholeSection } from "@/showcase/lib/demo";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("API_BASE_URL", "http://api:8000");
  vi.stubEnv("SHOWCASE_RELEASE", "v0.2.0-rc.2");
});

describe("wholeSection", () => {
  it("asks for one window after another until the end", async () => {
    for (const next_offset of [100_000, 200_000, null]) {
      fetchMock.mockResolvedValueOnce(Response.json({ next_offset }));
    }

    const windows = await wholeSection("0001652044-26-000012", "8");

    expect(windows.map((window) => window.next_offset)).toEqual([100_000, 200_000, null]);
    expect(fetchMock.mock.calls.map(([url]) => new URL(String(url)).searchParams.get("offset")))
      .toEqual(["0", "100000", "200000"]);
  });

  it("fails, and with it the build, when a window is missing", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ next_offset: 100_000 }));
    fetchMock.mockResolvedValueOnce(Response.json({ detail: "gone" }, { status: 500 }));

    await expect(wholeSection("0001652044-26-000012", "8")).rejects.toThrow("gone");
  });
});

describe("installCommand", () => {
  const releases = "https://github.com/savya14/marketlens/releases";

  it("names a trial release, which is never the latest one", () => {
    expect(installCommand("v0.2.0-rc.2")).toBe(
      `curl -fsSL ${releases}/download/v0.2.0-rc.2/install.sh | MARKETLENS_RELEASE=v0.2.0-rc.2 bash`,
    );
  });

  it("is the short one for a real release", () => {
    expect(installCommand("v0.2.0", 9000)).toBe(
      `curl -fsSL ${releases}/latest/download/install.sh | MARKETLENS_PORT=9000 bash`,
    );
    expect(installCommand("v0.2.0")).toBe(
      `curl -fsSL ${releases}/latest/download/install.sh | bash`,
    );
  });
});

describe("dataLine", () => {
  it("names both days after a refresh", () => {
    expect(dataLine("2026-12-18", "2026-12-24")).toBe(
      "Filings up to Dec 18, 2026. Refreshed on Dec 24, 2026.",
    );
  });

  it("never claims a refresh that did not happen", () => {
    expect(dataLine("2026-12-18", undefined)).toBe(
      "Filings up to Dec 18, 2026. Not refreshed since release v0.2.0-rc.2.",
    );
  });

  it("fails without the release instead of naming none", () => {
    vi.stubEnv("SHOWCASE_RELEASE", "");

    expect(() => dataLine("2026-12-18", undefined)).toThrow("SHOWCASE_RELEASE is not set");
  });
});
