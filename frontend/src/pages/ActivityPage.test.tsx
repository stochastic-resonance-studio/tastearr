import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";
import ActivityPage from "./ActivityPage";

const json = (o: unknown) => new Response(JSON.stringify(o), { status: 200 });

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
}

beforeEach(() => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
    const u = String(url);
    if (u.includes("/api/health/upstreams"))
      return json({ checked_at: "t", upstreams: {
        musicbrainz: { ok: true, latency_ms: 12, detail: "HTTP 200" },
        lidarr: { ok: false, latency_ms: 0, detail: "HTTP 500" },
      } });
    if (u.includes("/api/activity")) {
      const since = Number(new URL(u, "http://x").searchParams.get("since") || "0");
      if (since >= 2) return json({ events: [], max_seq: 2 });
      return json({ events: [
        { seq: 1, ts: new Date().toISOString(), level: "INFO", logger: "tastearr.pipeline", message: "refresh start" },
        { seq: 2, ts: new Date().toISOString(), level: "WARNING", logger: "tastearr.pipeline", message: "MB resolve failed for X" },
      ], max_seq: 2 });
    }
    if (u.includes("/api/stats")) return json({ pending: 3, approved: 1, banned: 0, removed: 0 });
    if (u.includes("/api/refresh/backfill/overview"))
      return json({ discovered: false, floors: null, years: [], job: { running: false, status: "idle", current_year: null, years_total: 0, years_done: 0, result: null, error: null } });
    if (u.includes("/api/refresh/status")) return json({ running: false, last_result: { suggestions_upserted: 5 }, last_error: null });
    return json({});
  });
});

describe("ActivityPage", () => {
  it("renders upstream chips and activity events", async () => {
    render(wrap(<ActivityPage />));
    await screen.findByText("musicbrainz");
    expect(screen.getByText("lidarr")).toBeDefined();
    await screen.findByText("MB resolve failed for X");
    expect(screen.getByText("refresh start")).toBeDefined();
  });

  it("filters to warnings and errors", async () => {
    render(wrap(<ActivityPage />));
    await screen.findByText("refresh start");
    fireEvent.click(screen.getByText(/Warnings & errors/));
    await waitFor(() => expect(screen.queryByText("refresh start")).toBeNull());
    expect(screen.getByText("MB resolve failed for X")).toBeDefined();
  });

  it("Recheck forces past the upstream cache (force=1)", async () => {
    const calls: string[] = [];
    (globalThis.fetch as unknown as { mockImplementation: (f: (u: RequestInfo | URL) => Promise<Response>) => void })
      .mockImplementation(async (url: RequestInfo | URL) => {
        const u = String(url);
        calls.push(u);
        if (u.includes("/api/health/upstreams"))
          return json({ checked_at: "t", upstreams: { musicbrainz: { ok: true, latency_ms: 9, detail: "HTTP 200" } } });
        if (u.includes("/api/activity")) return json({ events: [], max_seq: 0 });
        if (u.includes("/api/stats")) return json({ pending: 0, approved: 0, banned: 0, removed: 0 });
        if (u.includes("/api/refresh/backfill/overview"))
          return json({ discovered: false, floors: null, years: [], job: { running: false, status: "idle", current_year: null, years_total: 0, years_done: 0, result: null, error: null } });
        if (u.includes("/api/refresh/status")) return json({ running: false, last_result: null, last_error: null });
        return json({});
      });
    render(wrap(<ActivityPage />));
    await screen.findByText("musicbrainz");
    // initial load used the cached (non-forcing) variant
    expect(calls.some((u) => u.includes("/api/health/upstreams?force=0"))).toBe(true);
    fireEvent.click(screen.getByText("Recheck"));
    await waitFor(() =>
      expect(calls.some((u) => u.includes("/api/health/upstreams?force=1"))).toBe(true)
    );
  });
});
