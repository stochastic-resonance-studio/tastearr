import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import FilterBar, { Filters } from "./FilterBar";

const BASE: Filters = { source: "", year: "", confidence: "", compatible: "", lidarr_view: "", genres: "", macros: "", sort: "release" };

function opts(labelRe: RegExp): string[] {
  const select = screen.getByLabelText(labelRe) as HTMLSelectElement;
  return Array.from(select.options).map((o) => o.value);
}

describe("FilterBar source options", () => {
  it("renders the source options passed in (data-driven), not a hardcoded list", () => {
    render(<FilterBar value={BASE} onChange={() => {}} search="" onSearch={() => {}}
      sources={["bandcamp", "consequence"]} />);
    expect(opts(/filter by source/i)).toEqual(["", "bandcamp", "consequence"]);
  });

  it("keeps the selected source visible even when it's no longer in the results", () => {
    // e.g. the source was disabled after a scan; its leftover results stay filterable
    render(<FilterBar value={{ ...BASE, source: "pitchfork" }} onChange={() => {}}
      search="" onSearch={() => {}} sources={["bandcamp"]} />);
    expect(opts(/filter by source/i)).toEqual(["", "pitchfork", "bandcamp"]);
  });

  it("offers the 3-way Lidarr ownership filter and reports the chosen view", () => {
    const onChange = vi.fn();
    render(<FilterBar value={BASE} onChange={onChange} search="" onSearch={() => {}} sources={[]} />);
    expect(opts(/filter by lidarr ownership/i)).toEqual(["", "hide_owned", "show_all"]);
    fireEvent.change(screen.getByLabelText(/filter by lidarr ownership/i), { target: { value: "show_all" } });
    expect(onChange).toHaveBeenCalledWith({ ...BASE, lidarr_view: "show_all" });
  });

  it("offers a 'Recently added' sort backed by the created value", () => {
    render(<FilterBar value={BASE} onChange={() => {}} search="" onSearch={() => {}} sources={[]} />);
    const sort = screen.getByLabelText(/sort by/i) as HTMLSelectElement;
    const created = Array.from(sort.options).find((o) => o.value === "created");
    expect(created?.textContent).toContain("Recently added");
  });

  it("emits a macros value when a macro is picked", () => {
    const onChange = vi.fn();
    render(<FilterBar value={BASE} onChange={onChange} search="" onSearch={() => {}}
      sources={[]} genreGroups={[{ macro: "Electronic", genres: ["techno"] }]} />);
    fireEvent.click(screen.getByRole("button", { name: /filter by genres/i }));
    fireEvent.click(screen.getByLabelText(/all Electronic/i));
    expect(onChange).toHaveBeenCalledWith({ ...BASE, macros: "Electronic" });
  });
});
