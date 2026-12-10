import { describe, expect, it, vi } from "vitest";
import { ApiError, createLink, errorMessage, linkStats } from "./api";

function respond(status: number, body: unknown): typeof fetch {
  return vi.fn(async () => new Response(JSON.stringify(body), { status })) as unknown as typeof fetch;
}

describe("createLink", () => {
  it("posts the URL as JSON and returns the link", async () => {
    const fetcher = respond(201, { code: "abc1234" });
    const link = await createLink("https://example.org", fetcher);

    expect(link.code).toBe("abc1234");
    const [url, init] = vi.mocked(fetcher).mock.calls[0] ?? [];
    expect(url).toMatch(/\/links$/);
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe('{"url":"https://example.org"}');
  });

  it("turns validation problems into a message", async () => {
    const fetcher = respond(422, {
      error: "invalid request",
      problems: [{ field: "url", message: "URL scheme should be 'http' or 'https'" }],
    });
    await expect(createLink("ftp://x", fetcher)).rejects.toEqual(
      new ApiError(422, "URL scheme should be 'http' or 'https'"),
    );
  });

  it("reports a network failure as status 0", async () => {
    const fetcher = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;
    await expect(createLink("https://example.org", fetcher)).rejects.toMatchObject({ status: 0 });
  });
});

describe("linkStats", () => {
  it("escapes the code in the path", async () => {
    const fetcher = respond(404, { error: "no link with that code" });
    await expect(linkStats("a/b", fetcher)).rejects.toThrow("No link with that code.");
    expect(vi.mocked(fetcher).mock.calls[0]?.[0]).toMatch(/\/links\/a%2Fb\/stats$/);
  });
});

describe("errorMessage", () => {
  it("falls back for bodies without an error", () => {
    expect(errorMessage({})).toBe("Something went wrong.");
    expect(errorMessage(null)).toBe("Something went wrong.");
  });
});
