import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";
import SuggestionsView from "./SuggestionsView";

const ROWS = [
  {
    id: 1, artist_mbid: "a", artist_name: "Radiohead", album_name: "Kid A", year: 2000,
    sources: ["aoty"], rank: 1, score: 91, confidence: "high", genres: ["Art Rock"],
    genre_match_score: 4, compatible: true, state: "pending", album_mbid: "rg1",
    source_details: [{ source: "aoty", rank: 1, score: 91 }],
  },
  {
    id: 2, artist_mbid: "b", artist_name: "Alvvays", album_name: "Blue Rev", year: 2022,
    sources: ["pitchfork"], rank: 2, score: 88, confidence: "high", genres: ["Dream Pop"],
    genre_match_score: 2, compatible: true, state: "pending", album_mbid: "rg2",
    source_details: [{ source: "pitchfork", rank: 2, score: null }],
  },
];

function wrap(ui: React.ReactNode) {
  return (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/discover"]}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
    const u = String(url);
    if (u.includes("/api/suggestions?")) return new Response(JSON.stringify(ROWS), { status: 200 });
    if (u.includes("/api/profile"))
      return new Response(
        JSON.stringify({ top_genres: [{ genre: "Art Rock", weight: 4 }], macro_groups: [], total_artists: 10 }),
        { status: 200 }
      );
    return new Response("[]", { status: 200 });
  });
});

describe("SuggestionsView", () => {
  it("lists rows then filters by search text", async () => {
    render(wrap(<SuggestionsView state="pending" title="Discover" />));
    await waitFor(() => expect(screen.getByText("Radiohead")).toBeDefined());
    expect(screen.getByText("Alvvays")).toBeDefined();
    fireEvent.change(screen.getByPlaceholderText(/search/i), { target: { value: "radio" } });
    await waitFor(() => expect(screen.queryByText("Alvvays")).toBeNull());
    expect(screen.getByText("Radiohead")).toBeDefined();
  });

  it("defaults the year filter to the current year and loads year options from the API", async () => {
    const yr = new Date().getFullYear();
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      const u = String(url);
      calls.push(u);
      if (u.includes("/api/suggestions/years"))
        return new Response(JSON.stringify([2026, 2022, 2000]), { status: 200 });
      if (u.includes("/api/suggestions?"))
        return new Response(JSON.stringify(ROWS), { status: 200 });
      if (u.includes("/api/profile"))
        return new Response(JSON.stringify({ top_genres: [], macro_groups: [], total_artists: 0 }), { status: 200 });
      return new Response("[]", { status: 200 });
    });

    render(wrap(<SuggestionsView state="pending" title="Discover" />));
    await waitFor(() => expect(screen.getByText("Radiohead")).toBeDefined());

    // the default suggestions query carries the current year, server-side
    expect(calls.some((u) => u.includes(`year=${yr}`))).toBe(true);
    // the year dropdown is populated from the /years endpoint, not from the rows
    expect(calls.some((u) => u.includes("/api/suggestions/years"))).toBe(true);
    expect(screen.getByLabelText(/filter by year/i)).toBeDefined();
    // the 2026 option only exists in the endpoint, not in ROWS, so it proves endpoint-sourcing
    expect(screen.getByRole("option", { name: "2026" })).toBeDefined();
  });

  it("does not default the year filter for non-pending states", async () => {
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
      const u = String(url);
      calls.push(u);
      if (u.includes("/api/suggestions/years"))
        return new Response(JSON.stringify([2026, 2022, 2000]), { status: 200 });
      if (u.includes("/api/suggestions?"))
        return new Response(JSON.stringify(ROWS), { status: 200 });
      if (u.includes("/api/profile"))
        return new Response(JSON.stringify({ top_genres: [], macro_groups: [], total_artists: 0 }), { status: 200 });
      return new Response("[]", { status: 200 });
    });

    render(wrap(<SuggestionsView state="approved" title="Approved" />));
    await waitFor(() => expect(screen.getByText("Radiohead")).toBeDefined());

    const suggestionCalls = calls.filter((u) => u.includes("/api/suggestions?"));
    expect(suggestionCalls.length).toBeGreaterThan(0);
    expect(suggestionCalls.every((u) => !u.includes("year="))).toBe(true);
  });

  it("warms detail for the loaded rows", async () => {
    const calls: { url: string; body: string | null }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
      const u = String(url);
      calls.push({ url: u, body: (init?.body as string) ?? null });
      if (u.includes("/api/suggestions/years")) return new Response("[]", { status: 200 });
      if (u.includes("/api/suggestions/sources")) return new Response("[]", { status: 200 });
      if (u.includes("/api/suggestions/genres")) return new Response("[]", { status: 200 });
      if (u.includes("/api/suggestions?")) return new Response(JSON.stringify(ROWS), { status: 200 });
      if (u.includes("/api/profile")) return new Response(JSON.stringify({ top_genres: [], macro_groups: [], total_artists: 0 }), { status: 200 });
      if (u.includes("/api/detail/warm")) return new Response(JSON.stringify({ queued: 2 }), { status: 200 });
      return new Response("{}", { status: 200 });
    });
    render(wrap(<SuggestionsView state="pending" title="Discover" />));
    await waitFor(() => expect(screen.getByText("Radiohead")).toBeDefined());
    await waitFor(() => {
      const warm = calls.find((c) => c.url.includes("/api/detail/warm"));
      expect(warm).toBeDefined();
      expect(JSON.parse(warm!.body!).ids.sort()).toEqual([1, 2]);
    });
  });
});
