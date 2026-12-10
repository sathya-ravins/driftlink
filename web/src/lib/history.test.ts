import { describe, expect, it } from "vitest";
import type { Link } from "./api";
import { loadSaved, parseSaved, remember, storeSaved } from "./history";

const link = (code: string): Link => ({
  code,
  short_url: `https://drift.example/${code}`,
  url: "https://example.org",
  created_at: "2026-12-10T12:00:00+00:00",
  drift: null,
});

describe("remember", () => {
  it("puts the newest link first and drops the API-only fields", () => {
    const saved = remember(remember([], link("aaaaaaa")), link("bbbbbbb"));
    expect(saved.map((entry) => entry.code)).toEqual(["bbbbbbb", "aaaaaaa"]);
    expect(saved[0]).not.toHaveProperty("drift");
  });

  it("does not list the same code twice", () => {
    const saved = remember(remember([], link("aaaaaaa")), link("aaaaaaa"));
    expect(saved).toHaveLength(1);
  });

  it("keeps at most 50 links", () => {
    let saved = remember([], link("0000000"));
    for (let i = 1; i <= 60; i++) saved = remember(saved, link(String(i).padStart(7, "0")));
    expect(saved).toHaveLength(50);
    expect(saved[0]?.code).toBe("0000060");
  });
});

describe("parseSaved", () => {
  it("ignores missing, broken and malformed data", () => {
    expect(parseSaved(null)).toEqual([]);
    expect(parseSaved("{not json")).toEqual([]);
    expect(parseSaved('{"code": "x"}')).toEqual([]);
    expect(parseSaved('[{"code": "x"}, 3]')).toEqual([]);
  });
});

describe("storage access", () => {
  it("survives storage that throws", () => {
    const throwing = {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("quota");
      },
    };
    expect(loadSaved(throwing)).toEqual([]);
    expect(() => storeSaved(throwing, [])).not.toThrow();
  });
});
