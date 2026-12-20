import { describe, it, expect } from "vitest";
import { progressText } from "./RefreshButton";

describe("progressText", () => {
  it("shows the source being scraped", () => {
    expect(progressText({ phase: "scraping", source: "consequence", scraped: 42 }))
      .toBe("Scraping consequence… (42 found)");
  });

  it("shows resolution progress out of total", () => {
    expect(progressText({ phase: "resolving", resolve_done: 75, resolve_total: 312 }))
      .toBe("Resolving 75/312 via MusicBrainz…");
  });

  it("falls back gracefully with no progress", () => {
    expect(progressText(null)).toBe("Working…");
    expect(progressText({})).toBe("Working…");
  });
});
