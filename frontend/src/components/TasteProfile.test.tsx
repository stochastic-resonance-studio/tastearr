import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi } from "vitest";
import TasteProfile from "./TasteProfile";

describe("TasteProfile", () => {
  it("renders top genres and links to the Taste page", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({
      total_artists: 3, total_albums: 9, total_genres: 2,
      top_genres: [{ genre: "Electronic", weight: 2, share: 1, tier: "neutral" }],
      macro_groups: [],
      top_artists: [], eras: [], summary: { headline: "", eclecticness: 0, label: "Focused" },
      loved: [], blocked: [], recent: [],
    }), { status: 200 }));
    render(<QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><TasteProfile /></MemoryRouter>
    </QueryClientProvider>);
    await waitFor(() => expect(screen.getByText("Electronic")).toBeDefined());
    const link = screen.getByRole("link", { name: /taste/i }) as HTMLAnchorElement;
    expect(link.getAttribute("href")).toBe("/taste");
  });
});
