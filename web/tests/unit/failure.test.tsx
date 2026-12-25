import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Failure } from "@/components/failure";
import { ApiError } from "@/lib/api/client";

const said = (error: unknown) =>
  renderToStaticMarkup(<Failure error={error} retry={() => {}} />).replace(/<[^>]*>/g, "");

describe("Failure", () => {
  it("says how long to wait when the limit is reached", () => {
    expect(said(new ApiError(429, "x", null, 12))).toContain("Try again in 12 s.");
  });

  it("assumes a minute when the API does not say it", () => {
    expect(said(new ApiError(429, "x", null))).toContain("Try again in 60 s.");
  });

  it("offers to try again after any other failure, and does not repeat what the API said", () => {
    for (const error of [new ApiError(500, "secret", "r1"), new TypeError("failed to fetch")]) {
      expect(said(error)).toContain("did not answer as expected. Try again");
      expect(said(error)).not.toMatch(/secret|fetch/);
    }
  });
});
