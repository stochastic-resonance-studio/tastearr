import { describe, it, expect } from "vitest";
import { listenLinks, coverArtUrl, mbReleaseGroupUrl } from "./links";

describe("links", () => {
  it("builds encoded search links", () => {
    const l = listenLinks("Godspeed You!", "F#A#");
    expect(l.spotify).toContain("open.spotify.com/search/");
    expect(l.youtube).toContain(encodeURIComponent("Godspeed You! F#A#"));
    expect(l.bandcamp).toContain("bandcamp.com/search?q=");
  });
  it("builds cover art + MB urls", () => {
    expect(coverArtUrl("rg-1")).toBe("/api/cover/rg-1");
    expect(mbReleaseGroupUrl("rg-1")).toBe("https://musicbrainz.org/release-group/rg-1");
  });
});
