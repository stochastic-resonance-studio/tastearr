import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";
import BackfillPanel from "./BackfillPanel";

const idleJob = {
  running: false, status: "idle", current_year: null,
  years_total: 0, years_done: 0, result: null, error: null,
};

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
}

function mockFetch(overview: unknown, startBody: unknown = { started: true }) {
  const calls: { url: string; method: string }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    const u = String(url);
    calls.push({ url: u, method: (init?.method ?? "GET").toUpperCase() });
    if (u.includes("/api/refresh/backfill/overview"))
      return new Response(JSON.stringify(overview), { status: 200 });
    if (u.includes("/api/refresh/backfill/"))
      return new Response(JSON.stringify(startBody), { status: 200 });
    return new Response("{}", { status: 200 });
  });
  return calls;
}

beforeEach(() => vi.restoreAllMocks());

describe("BackfillPanel", () => {
  it("shows a discover button before discovery and posts to /discover", async () => {
    const calls = mockFetch({ discovered: false, floors: null, years: [], job: idleJob });
    render(wrap(<BackfillPanel />));
    fireEvent.click(await screen.findByText("Discover available years"));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.includes("/api/refresh/backfill/discover"))).toBe(true)
    );
  });

  it("renders a year grid with counts and fetches a specific year", async () => {
    const calls = mockFetch({
      discovered: true, floors: { aoty: 2024 },
      years: [{ year: 2026, count: 12 }, { year: 2025, count: 3 }, { year: 2024, count: 0 }],
      job: idleJob,
    });
    render(wrap(<BackfillPanel />));
    await screen.findByText("2025");
    // count is visible for a row
    expect(screen.getByText(/12 suggestions/)).toBeDefined();
    // fetch the 2025 row
    const row2025 = screen.getByText("2025").closest("[data-year]") as HTMLElement;
    fireEvent.click(row2025.querySelector("button")!);
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url.includes("/api/refresh/backfill/year/2025"))).toBe(true)
    );
  });

  it("disables fetch and marks the active year while a job runs", async () => {
    mockFetch({
      discovered: true, floors: { aoty: 2024 },
      years: [{ year: 2026, count: 12 }, { year: 2025, count: 3 }],
      job: { ...idleJob, running: true, status: "running", current_year: 2025 },
    });
    render(wrap(<BackfillPanel />));
    await screen.findByText("Fetching…");
    const row2026 = screen.getByText("2026").closest("[data-year]") as HTMLElement;
    expect(row2026.querySelector("button")!.hasAttribute("disabled")).toBe(true);
  });

  it("surfaces a blocked start when a refresh is already running", async () => {
    mockFetch(
      { discovered: false, floors: null, years: [], job: idleJob },
      { started: false, reason: "already running" }
    );
    render(wrap(<BackfillPanel />));
    fireEvent.click(await screen.findByText("Discover available years"));
    await screen.findByText(/Can't start: already running/);
  });
});
