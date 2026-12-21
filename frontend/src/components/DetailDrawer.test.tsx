import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";
import DetailDrawer from "./DetailDrawer";
import type { Suggestion } from "../types";

const suggestion: Suggestion = {
  id: 1, artist_mbid: "art-1", artist_name: "Radiohead", album_name: "Kid A", year: 2000,
  sources: ["aoty", "pitchfork"], rank: 1, score: 91, confidence: "high",
  genres: ["Art Rock", "Electronic"], genre_match_score: 4, compatible: true, state: "pending",
  album_mbid: "rg-1", release_date: null,
  source_details: [{ source: "aoty", rank: 1, score: 91 }, { source: "pitchfork", rank: 3, score: null }],
};

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
}

describe("DetailDrawer", () => {
  it("closes on Escape", () => {
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => {}));
    const onClose = vi.fn();
    render(wrap(<DetailDrawer suggestion={suggestion} matchedGenres={new Set()} onAction={() => {}} onClose={onClose} />));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders source breakdown, tracklist, and listen links", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      artist_mbid: "art-1", album_mbid: "rg-1", release_date: "2000-10-02",
      tracklist: [{ position: 1, title: "Everything In Its Right Place", length_ms: 251000 }],
      artist: { area: "United Kingdom", tags: ["art rock"], links: [{ label: "Wikipedia", url: "https://w/x" }] },
    }), { status: 200 }));
    render(wrap(<DetailDrawer suggestion={suggestion} matchedGenres={new Set(["Art Rock"])}
      onAction={() => {}} onClose={() => {}} />));
    expect(screen.getByText("Kid A")).toBeDefined();
    // source breakdown (from props, immediate)
    expect(screen.getByText(/aoty/i)).toBeDefined();
    // async detail
    await waitFor(() => expect(screen.getByText(/Everything In Its Right Place/)).toBeDefined());
    expect(screen.getByText(/United Kingdom/)).toBeDefined();
    const spotify = screen.getByRole("link", { name: /spotify/i }) as HTMLAnchorElement;
    expect(spotify.href).toContain("open.spotify.com/search/");
  });

  it("resets cover art fallback when selected album changes", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      artist_mbid: "art-1", album_mbid: "rg-a", release_date: "2000-10-02",
      tracklist: [], artist: { area: "", tags: [], links: [] },
    }), { status: 200 }));

    const suggestionA: Suggestion = {
      ...suggestion, id: 1, album_mbid: "rg-a",
    };
    const suggestionB: Suggestion = {
      ...suggestion, id: 2, album_mbid: "rg-b",
    };

    const { rerender, container } = render(wrap(
      <DetailDrawer suggestion={suggestionA} matchedGenres={new Set()}
        onAction={() => {}} onClose={() => {}} />
    ));

    // Verify cover image is present for suggestion A
    let img = container.querySelector("img") as HTMLImageElement;
    expect(img).toBeDefined();
    expect(img.src).toContain("rg-a");

    // Simulate cover art error (404)
    fireEvent.error(img);

    // Verify cover image is gone after error
    expect(container.querySelector("img")).toBeNull();

    // Rerender with suggestion B (different album) - triggers useEffect reset
    rerender(wrap(
      <DetailDrawer suggestion={suggestionB} matchedGenres={new Set()}
        onAction={() => {}} onClose={() => {}} />
    ));

    // Verify cover image is present again for suggestion B (artOk was reset by useEffect)
    img = container.querySelector("img") as HTMLImageElement;
    expect(img).toBeDefined();
    expect(img.src).toContain("rg-b");
  });

  it("shows the placeholder (no img) when switching to a coverless album", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      artist_mbid: "art-1", album_mbid: "", release_date: null,
      tracklist: [], artist: { area: "", tags: [], links: [] },
    }), { status: 200 }));

    const withArt: Suggestion = { ...suggestion, id: 1, album_mbid: "rg-has-art" };
    const noArt: Suggestion = { ...suggestion, id: 2, album_mbid: "" };

    const { rerender, container } = render(wrap(
      <DetailDrawer suggestion={withArt} matchedGenres={new Set()} onAction={() => {}} onClose={() => {}} />
    ));
    expect((container.querySelector("img") as HTMLImageElement).src).toContain("rg-has-art");

    // Switch to an album with no cover art — must NOT keep showing the previous cover.
    rerender(wrap(
      <DetailDrawer suggestion={noArt} matchedGenres={new Set()} onAction={() => {}} onClose={() => {}} />
    ));
    expect(container.querySelector("img")).toBeNull();          // no stale/previous cover
    expect(screen.getByText("RA")).toBeDefined();               // placeholder initials (Radiohead)
  });

  it("polls and fills in place while the album is warming", async () => {
    vi.useFakeTimers();
    let call = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      call += 1;
      const warming = call === 1; // first read cold/warming, then persisted
      return new Response(JSON.stringify({
        artist_mbid: "art-1", album_mbid: "rg-1",
        release_date: warming ? null : "2000-10-02",
        tracklist: warming ? [] : [{ position: 1, title: "Idioteque", length_ms: 1000 }],
        artist: { area: warming ? null : "United Kingdom", tags: [], links: [] },
        warming,
      }), { status: 200 });
    });
    try {
      render(wrap(<DetailDrawer suggestion={suggestion} matchedGenres={new Set()}
        onAction={() => {}} onClose={() => {}} />));
      await vi.waitFor(() => expect(call).toBe(1));
      expect(screen.queryByText(/Idioteque/)).toBeNull();      // warming: not shown yet
      await vi.advanceTimersByTimeAsync(3000);                 // cross the 2.5s poll
      await vi.waitFor(() => expect(screen.getByText(/Idioteque/)).toBeDefined());
      expect(call).toBeGreaterThanOrEqual(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders the Deezer player when deezer_album_id is present", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      artist_mbid: "art-1", album_mbid: "rg-1", release_date: "2000-10-02",
      tracklist: [], artist: { area: "", tags: [], links: [] },
      deezer_album_id: 12345,
    }), { status: 200 }));
    const { container } = render(wrap(<DetailDrawer suggestion={suggestion}
      matchedGenres={new Set()} onAction={() => {}} onClose={() => {}} />));
    await waitFor(() => {
      const iframe = container.querySelector('iframe[title="Deezer player"]') as HTMLIFrameElement;
      expect(iframe).not.toBeNull();
      expect(iframe.src).toBe("https://widget.deezer.com/widget/dark/album/12345");
    });
  });

  it("renders no Deezer player when deezer_album_id is absent", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      artist_mbid: "art-1", album_mbid: "rg-1", release_date: "2000-10-02",
      tracklist: [], artist: { area: "", tags: [], links: [] },
    }), { status: 200 }));
    const { container } = render(wrap(<DetailDrawer suggestion={suggestion}
      matchedGenres={new Set()} onAction={() => {}} onClose={() => {}} />));
    // listen links confirm the detail rendered
    await waitFor(() => expect(screen.getByRole("link", { name: /spotify/i })).toBeDefined());
    expect(container.querySelector('iframe[title="Deezer player"]')).toBeNull();
  });
});
