import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, afterEach } from "vitest";
import SettingsPage from "./SettingsPage";

const settings = {
  lidarr_url: "http://lidarr:8686", lidarr_api_key: "", lidarr_api_key_set: "true",
  refresh_cron: "0 6 * * 1", sources: "aoty", discogs_token: "", discogs_token_set: "false",
};

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>;
}

function mockFetch(putStatus: number) {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url === "/api/settings" && init?.method === "PUT") {
      return new Response(JSON.stringify(putStatus === 200 ? settings : { detail: "invalid refresh_cron" }),
        { status: putStatus });
    }
    if (url === "/api/settings") return new Response(JSON.stringify(settings), { status: 200 });
    if (url === "/api/refresh/backfill/overview") {
      return new Response(JSON.stringify({
        discovered: false, floors: null, years: [],
        job: { running: false, status: "idle", current_year: null, years_total: 0, years_done: 0, result: null, error: null },
      }), { status: 200 });
    }
    return new Response("[]", { status: 200 });
  });
}

afterEach(() => vi.restoreAllMocks());

describe("SettingsPage", () => {
  it("shows the stored-secret placeholder and never a key value", async () => {
    mockFetch(200);
    render(wrap(<SettingsPage />));
    const key = await screen.findByPlaceholderText(/saved — leave blank to keep/i);
    expect((key as HTMLInputElement).type).toBe("password");
    expect((key as HTMLInputElement).value).toBe("");
  });

  it("reports a rejected save instead of claiming success", async () => {
    mockFetch(422);
    render(wrap(<SettingsPage />));
    await screen.findByDisplayValue("0 6 * * 1");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText(/not saved/i)).toBeDefined());
    expect(screen.queryByText("Saved.")).toBeNull();
  });
});
