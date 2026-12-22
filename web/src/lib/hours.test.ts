import { describe, expect, it } from "vitest";
import { hourBucket, lastSettledHours, noiseStandardDeviation } from "./hours";

describe("lastSettledHours", () => {
  const now = new Date("2026-12-10T14:35:00Z");

  it("leaves out the current hour and the one that just closed", () => {
    const slots = lastSettledHours([], now, 3);
    expect(slots.map((slot) => slot.hour)).toEqual(["2026-12-10T10", "2026-12-10T11", "2026-12-10T12"]);
  });

  it("fills published counts and marks the rest as null", () => {
    const slots = lastSettledHours(
      [
        { hour: "2026-12-10T11", clicks: 7 },
        { hour: "2026-12-10T14", clicks: 2 },
      ],
      now,
      3,
    );
    expect(slots.map((slot) => slot.clicks)).toEqual([null, 7, null]);
  });

  it("crosses midnight in UTC", () => {
    const slots = lastSettledHours([], new Date("2026-12-11T00:10:00Z"), 2);
    expect(slots.map((slot) => slot.hour)).toEqual(["2026-12-10T21", "2026-12-10T22"]);
  });
});

describe("hourBucket", () => {
  it("matches the API's UTC hour format", () => {
    expect(hourBucket(new Date("2026-06-01T00:15:00+01:00"))).toBe("2026-05-31T23");
  });
});

describe("noiseStandardDeviation", () => {
  it("matches the discrete Laplace variance 2a/(1-a)^2", () => {
    expect(noiseStandardDeviation(1)).toBeCloseTo(1.357, 3);
    expect(noiseStandardDeviation(0.5)).toBeGreaterThan(noiseStandardDeviation(1));
  });
});
