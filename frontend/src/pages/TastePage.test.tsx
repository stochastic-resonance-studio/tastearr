import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi } from "vitest";
import TastePage from "./TastePage";

const payload = {
  total_artists: 412, total_albums: 1830, total_genres: 63,
  top_genres: [
    { genre: "Electronic", weight: 90, share: 1, tier: "love" },
    { genre: "Pop", weight: 40, share: 0.44, tier: "block" },
  ],
  macro_groups: [
    { macro: "Electronic", weight: 90, share: 1, tier: "block",
      genres: [
        { genre: "Techno", weight: 60, share: 1, tier: "love", explicit: true },
        { genre: "House", weight: 30, share: 0.5, tier: "block", explicit: false },
      ] },
    { macro: "Rock", weight: 40, share: 0.44, tier: "neutral", genres: [
        { genre: "Indie Rock", weight: 40, share: 0.66, tier: "neutral", explicit: false } ] },
  ],
  top_artists: [{ name: "Aphex Twin", album_count: 12 }],
  eras: [{ decade: 1990, count: 5 }, { decade: 2020, count: 9 }],
  summary: { headline: "Eclectic · 63 genres · leans Electronic & Ambient", eclecticness: 0.86, label: "Eclectic" },
  loved: [{ genre: "Electronic", weight: 90 }],
  blocked: [{ genre: "Pop", weight: 40 }],
  recent: [{ name: "Four Tet", added: "2024-01-01" }],
};

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>;
}

describe("TastePage", () => {
  it("shows a loading state, not the connect-Lidarr hint, while the profile loads", () => {
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => {}));
    render(wrap(<TastePage />));
    expect(screen.getByRole("status").textContent).toMatch(/Loading your library/);
    expect(screen.queryByText(/Connect Lidarr/)).toBeNull();
  });

  it("renders tiles, genres, artists, eras, summary, and sections", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    await waitFor(() => expect(screen.getByRole("button", { name: /toggle Electronic/i })).toBeDefined());
    expect(screen.getByText("412")).toBeDefined();                 // artists tile
    expect(screen.getByText(/Aphex Twin/)).toBeDefined();          // top artist
    expect(screen.getByText(/leans Electronic/)).toBeDefined();    // summary headline
    expect(screen.getByText(/Four Tet/)).toBeDefined();            // recently added
  });

  it("renders macro rollup rows and expands to children", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    await waitFor(() => expect(screen.getByRole("button", { name: /toggle Electronic/i })).toBeDefined());
    expect(screen.queryByText("Techno")).toBeNull();                 // collapsed
    fireEvent.click(screen.getByRole("button", { name: /toggle Electronic/i }));
    expect(screen.getByText("Techno")).toBeDefined();                // expanded
  });

  it("clicking a macro tier button PUTs /api/macro-prefs", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    await waitFor(() => expect(screen.getByRole("button", { name: /love Electronic/i })).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /love Electronic/i }));
    await waitFor(() => {
      const calls = fetchMock.mock.calls.map((c) => String(c[0]) + JSON.stringify(c[1]?.body ?? ""));
      expect(calls.some((c) => c.includes("/api/macro-prefs") && c.includes("Electronic") && c.includes("love"))).toBe(true);
    });
  });

  it("clicking a child tier button PUTs /api/genre-prefs", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    await waitFor(() => expect(screen.getByRole("button", { name: /toggle Electronic/i })).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /toggle Electronic/i }));
    fireEvent.click(screen.getByRole("button", { name: /block Techno/i }));
    await waitFor(() => {
      const calls = fetchMock.mock.calls.map((c) => String(c[0]) + JSON.stringify(c[1]?.body ?? ""));
      expect(calls.some((c) => c.includes("/api/genre-prefs") && c.includes("Techno") && c.includes("block"))).toBe(true);
    });
  });

  it("clears a Blocked review chip to neutral via PUT", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    // the Blocked review section lists "Pop" with a clear (×) control
    await waitFor(() => expect(screen.getByRole("button", { name: /clear Pop/i })).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /clear Pop/i }));
    await waitFor(() => {
      const calls = fetchMock.mock.calls.map((c) => String(c[0]) + JSON.stringify(c[1]?.body ?? ""));
      expect(calls.some((c) => c.includes("/api/genre-prefs") && c.includes("Pop") && c.includes("neutral"))).toBe(true);
    });
  });

  it("calls rerank when 'Re-rank now' is clicked", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }));
    render(wrap(<TastePage />));
    await waitFor(() => expect(screen.getByText(/Re-rank now/i)).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: /Re-rank now/i }));
    await waitFor(() => expect(fetchMock.mock.calls.some((c) => String(c[0]).includes("/api/profile/rerank"))).toBe(true));
  });
});
