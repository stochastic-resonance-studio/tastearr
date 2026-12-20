import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";
import Sidebar from "./Sidebar";

function wrap(ui: React.ReactNode, path = "/discover") {
  return (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Sidebar", () => {
  it("renders nav sections with counts", async () => {
    // Sidebar renders RefreshButton, which also calls fetch — a shared Response
    // instance can only have its body read once, so return a fresh one per call.
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      Promise.resolve(new Response(
        JSON.stringify({ pending: 5, approved: 2, banned: 1, removed: 0 }), { status: 200 })));
    render(wrap(<Sidebar />));
    expect(screen.getByText("Discover")).toBeDefined();
    expect(screen.getByText("Approved")).toBeDefined();
    await waitFor(() => expect(screen.getByText("5")).toBeDefined());
  });
});
