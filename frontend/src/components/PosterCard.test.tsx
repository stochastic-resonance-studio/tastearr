import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import PosterCard from "./PosterCard";
import type { Suggestion } from "../types";

const row: Suggestion = {
  id: 1, artist_mbid: "a", artist_name: "Radiohead", album_name: "Kid A", year: 2000,
  sources: ["aoty"], rank: 1, score: 91, confidence: "high", genres: ["Art Rock"],
  genre_match_score: 4, compatible: true, state: "pending", album_mbid: "",
  release_date: null, source_details: [{ source: "aoty", rank: 1, score: 91 }],
};

describe("PosterCard", () => {
  it("renders album + fires approve without selecting detail", () => {
    const onAction = vi.fn(), onSelectDetail = vi.fn();
    render(<PosterCard row={row} matched={new Set()} selected={false} isDetail={false}
      onToggle={() => {}} onSelectDetail={onSelectDetail} onAction={onAction} />);
    expect(screen.getByText("Kid A")).toBeDefined();
    fireEvent.click(screen.getByRole("button", { name: /approve/i }));
    expect(onAction).toHaveBeenCalledWith(1, "approve");
    expect(onSelectDetail).not.toHaveBeenCalled();
  });
  it("shows placeholder when album_mbid empty (no cover art img)", () => {
    render(<PosterCard row={row} matched={new Set()} selected={false} isDetail={false}
      onToggle={() => {}} onSelectDetail={() => {}} onAction={() => {}} />);
    expect(screen.queryByRole("img")).toBeNull(); // empty album_mbid → placeholder, no <img>
  });
  it("does not fire onSelectDetail when keydown bubbles from nested Approve button", () => {
    const onSelectDetail = vi.fn(), onAction = vi.fn();
    render(<PosterCard row={row} matched={new Set()} selected={true} isDetail={false}
      onToggle={() => {}} onSelectDetail={onSelectDetail} onAction={onAction} />);
    const approveBtn = screen.getByRole("button", { name: /approve/i });
    fireEvent.keyDown(approveBtn, { key: "Enter" });
    expect(onSelectDetail).not.toHaveBeenCalled();
  });
});
