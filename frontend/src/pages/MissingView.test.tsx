import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";
import MissingView from "./MissingView";

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
}

const ROW = {
  id: 1, artist_key: "ghost", album_key: "album", artist_name: "Ghost Artist",
  album_name: "Ghost Album", year: 2025, sources: ["aoty"], source_details: [],
  reason: "no_result", state: "pending", first_seen: "", last_seen: "",
  submitted_at: null, resolved_mbid: null,
};

beforeEach(() => vi.restoreAllMocks());

describe("MissingView", () => {
  it("renders rows from /api/missing", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([ROW]), { status: 200 }));
    render(wrap(<MissingView />));
    await waitFor(() => expect(screen.getByText("Ghost Artist")).toBeDefined());
    expect(screen.getByText("Ghost Album")).toBeDefined();
  });

  it("Create on MB shows a preview drawer with the matched tracklist", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/seed"))
        return Promise.resolve(new Response(JSON.stringify({
          action: "https://musicbrainz.org/release/add",
          fields: { name: "Ghost Album", "mediums.0.track.0.name": "$20" },
          enrichment: { matched: true, source: "deezer", artist: "Ghost Artist",
            album: "Ghost Album", cover_url: "http://x/art.jpg",
            tracks: [{ position: 1, title: "$20", length_ms: 200000 }] },
          url: "https://musicbrainz.org/release/add?x=1",
        }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify([ROW]), { status: 200 }));
    });
    render(wrap(<MissingView />));
    await waitFor(() => expect(screen.getByText("Ghost Artist")).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /create on mb/i }));
    await waitFor(() => expect(screen.getByText(/\$20/)).toBeDefined());
    expect(screen.getByText(/deezer/i)).toBeDefined();
    expect(screen.getByRole("button", { name: /open mb form/i })).toBeDefined();
  });

  it("confirming the preview POSTs the seed form (with tracks) but does NOT mark the row submitted", async () => {
    const win = { location: { href: "" }, close: vi.fn() } as unknown as Window;
    vi.stubGlobal("open", vi.fn(() => win));
    let submitted: HTMLFormElement | null = null;
    const submitSpy = vi.spyOn(HTMLFormElement.prototype, "submit")
      .mockImplementation(function (this: HTMLFormElement) { submitted = this; });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/seed"))
        return Promise.resolve(new Response(JSON.stringify({
          action: "https://musicbrainz.org/release/add",
          fields: { name: "Ghost Album", "mediums.0.track.0.name": "$20" },
          enrichment: { matched: true, source: "deezer", artist: "Ghost Artist",
            album: "Ghost Album", cover_url: null,
            tracks: [{ position: 1, title: "$20", length_ms: 200000 }] },
          url: "u",
        }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify([ROW]), { status: 200 }));
    });
    render(wrap(<MissingView />));
    await waitFor(() => expect(screen.getByText("Ghost Artist")).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /create on mb/i }));
    await waitFor(() => expect(screen.getByRole("button", { name: /open mb form/i })).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /open mb form/i }));
    await waitFor(() => expect(submitSpy).toHaveBeenCalled());
    const values = Array.from((submitted as unknown as HTMLFormElement).querySelectorAll("input")).map((i) => [i.name, i.value]);
    expect(values).toContainEqual(["mediums.0.track.0.name", "$20"]);
    // no state change: the app must never POST /api/missing/{id}/submit on form-open
    expect(fetchSpy.mock.calls.some((c) => String(c[0]).includes("/submit"))).toBe(false);
  });

  it("shows 'Already on MusicBrainz' when the seed reports an existing record", async () => {
    const open = vi.fn();
    vi.stubGlobal("open", open);
    vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/seed"))
        return Promise.resolve(new Response(JSON.stringify({
          action: "https://musicbrainz.org/release/add", fields: {},
          enrichment: { matched: false, source: null, artist: null, album: null, cover_url: null, tracks: [] },
          existing_mb: { mbid: "rg-1", entity: "release-group", url: "https://musicbrainz.org/release-group/rg-1" },
          possible_mb: null,
          url: "u",
        }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify([ROW]), { status: 200 }));
    });
    render(wrap(<MissingView />));
    await waitFor(() => expect(screen.getByText("Ghost Artist")).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /create on mb/i }));
    await waitFor(() => expect(screen.getByText(/already on musicbrainz/i)).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /open on musicbrainz/i }));
    expect(open).toHaveBeenCalledWith("https://musicbrainz.org/release-group/rg-1", "_blank");
  });

  it("surfaces a fuzzy name match as a hint without blocking creation", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/seed"))
        return Promise.resolve(new Response(JSON.stringify({
          action: "https://musicbrainz.org/release/add", fields: {},
          enrichment: { matched: true, source: "itunes", artist: "Ghost Artist",
            album: "Ghost Album", cover_url: null,
            tracks: [{ position: 1, title: "$20", length_ms: 200000 }] },
          existing_mb: null,
          possible_mb: { mbid: "rg-maybe", entity: "release-group",
            url: "https://musicbrainz.org/release-group/rg-maybe",
            artist_name: "Ghost Artist", confidence: "fuzzy" },
          url: "u",
        }), { status: 200 }));
      return Promise.resolve(new Response(JSON.stringify([ROW]), { status: 200 }));
    });
    render(wrap(<MissingView />));
    await waitFor(() => expect(screen.getByText("Ghost Artist")).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /create on mb/i }));
    await waitFor(() => expect(screen.getByText(/possibly already on musicbrainz/i)).toBeDefined());
    // it's a hint, not a resolve — the create path stays available
    expect(screen.getByRole("button", { name: /open mb form/i })).toBeDefined();
  });
});
