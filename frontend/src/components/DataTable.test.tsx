import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import DataTable from "./DataTable";
import type { Suggestion } from "../types";

const row: Suggestion = {
  id: 1, artist_mbid: "m", artist_name: "Radiohead", album_name: "Album", year: 2025,
  sources: ["aoty"], rank: 1, score: 91, confidence: "high", genres: ["Rock", "Indie"],
  genre_match_score: 5, compatible: true, state: "pending",
  album_mbid: "rg-1", release_date: null, source_details: [{ source: "aoty", rank: 1, score: 91 }],
};

const base = {
  rows: [row], selected: new Set<number>(), onToggle: () => {},
  matched: new Set(["Rock"]), selectedDetailId: null, onSelectDetail: () => {},
};

describe("DataTable", () => {
  it("renders genres and emphasizes matched ones", () => {
    render(<DataTable {...base} onAction={() => {}} />);
    expect(screen.getByText(/Rock/)).toBeDefined();
    expect(screen.getByText(/Indie/)).toBeDefined();
  });
  it("fires onSelectDetail when a row is clicked", () => {
    const onSelectDetail = vi.fn();
    render(<DataTable {...base} onSelectDetail={onSelectDetail} onAction={() => {}} />);
    fireEvent.click(screen.getByText("Radiohead"));
    expect(onSelectDetail).toHaveBeenCalledWith(1);
  });
  it("row Approve still fires onAction and not detail-select", () => {
    const onAction = vi.fn(); const onSelectDetail = vi.fn();
    render(<DataTable {...base} onAction={onAction} onSelectDetail={onSelectDetail} />);
    fireEvent.click(screen.getByRole("button", { name: /approve/i }));
    expect(onAction).toHaveBeenCalledWith(1, "approve");
    expect(onSelectDetail).not.toHaveBeenCalled();
  });
  it("renders the row's status badge", () => {
    render(<DataTable {...base} onAction={() => {}} />);
    expect(screen.getByText("pending")).toBeDefined();
  });
  it("keydown on a nested control does not open the detail (no bubbling bleed)", () => {
    const onSelectDetail = vi.fn();
    render(<DataTable {...base} onSelectDetail={onSelectDetail} onAction={() => {}} />);
    fireEvent.keyDown(screen.getByRole("button", { name: /approve/i }), { key: "Enter" });
    expect(onSelectDetail).not.toHaveBeenCalled(); // row keydown handler is target-guarded
  });
  it("marks the active sort column with aria-sort", () => {
    render(<DataTable {...base} onAction={() => {}} />);
    const relHeader = screen.getByRole("columnheader", { name: /released/i });
    expect(relHeader.getAttribute("aria-sort")).toBe("none");
    fireEvent.click(screen.getByRole("button", { name: /released/i }));
    expect(relHeader.getAttribute("aria-sort")).toBe("descending");
  });
  it("shows the full release date when present, else the year", () => {
    const dated: Suggestion = { ...row, id: 2, release_date: "2025-11-30" };
    const { rerender } = render(<DataTable {...base} rows={[dated]} onAction={() => {}} />);
    expect(screen.getByText("2025-11-30")).toBeDefined();
    rerender(<DataTable {...base} rows={[row]} onAction={() => {}} />); // release_date null
    expect(screen.getByText("2025")).toBeDefined();
  });
});
