import { describe, it, expect, vi, beforeEach } from "vitest";
import { listSuggestions, getMissing, getSeedForm } from "./api";

beforeEach(() => { localStorage.setItem("appPassword", "secret"); });

describe("api", () => {
  it("sends X-App-Password header", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }));
    await listSuggestions("?state=pending");
    const init = spy.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["X-App-Password"]).toBe("secret");
  });
});

describe("missing api", () => {
  it("getMissing hits /api/missing with state, ordered by release year", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }));
    await getMissing("pending");
    expect(spy.mock.calls[0][0]).toBe("/api/missing?state=pending&sort=year");
    spy.mockRestore();
  });

  it("getSeedForm returns the POST action and fields", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({
        action: "https://musicbrainz.org/release/add",
        fields: { name: "The Record" },
        url: "https://musicbrainz.org/release/add?x=1",
      }), { status: 200 }));
    const r = await getSeedForm(7);
    expect(r.action).toBe("https://musicbrainz.org/release/add");
    expect(r.fields.name).toBe("The Record");
  });
});
