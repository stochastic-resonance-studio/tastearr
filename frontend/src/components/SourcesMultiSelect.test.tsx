import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";
import SourcesMultiSelect from "./SourcesMultiSelect";

function wrap(ui: React.ReactNode) {
  return <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>;
}

const SOURCES = [
  { name: "aoty", label: "Album of the Year", needs_flaresolverr: true },
  { name: "pitchfork", label: "Pitchfork", needs_flaresolverr: false },
  { name: "stereogum", label: "Stereogum", needs_flaresolverr: false },
];

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(SOURCES), { status: 200 }));
});

describe("SourcesMultiSelect", () => {
  it("checks the sources present in the comma value", async () => {
    render(wrap(<SourcesMultiSelect value="aoty,pitchfork" onChange={() => {}} />));
    await waitFor(() => expect(screen.getByLabelText("Stereogum")).toBeDefined());
    expect((screen.getByLabelText("Album of the Year") as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText("Stereogum") as HTMLInputElement).checked).toBe(false);
  });

  it("adds a source to the comma string when ticked", async () => {
    const onChange = vi.fn();
    render(wrap(<SourcesMultiSelect value="aoty" onChange={onChange} />));
    await waitFor(() => expect(screen.getByLabelText("Stereogum")).toBeDefined());
    fireEvent.click(screen.getByLabelText("Stereogum"));
    expect(onChange).toHaveBeenCalledWith("aoty,stereogum");
  });

  it("removes a source from the comma string when unticked", async () => {
    const onChange = vi.fn();
    render(wrap(<SourcesMultiSelect value="aoty,pitchfork" onChange={onChange} />));
    await waitFor(() => expect(screen.getByLabelText("Pitchfork")).toBeDefined());
    fireEvent.click(screen.getByLabelText("Pitchfork"));
    expect(onChange).toHaveBeenCalledWith("aoty");
  });
});
