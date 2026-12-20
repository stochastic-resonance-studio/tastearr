import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import StatusBadge from "./StatusBadge";
import ScoreChip from "./ScoreChip";
import GenreChips from "./GenreChips";

describe("primitives", () => {
  it("StatusBadge shows the state label", () => {
    render(<StatusBadge state="approved" />);
    expect(screen.getByText(/approved/i)).toBeDefined();
  });
  it("ScoreChip renders a score and em-dash for null", () => {
    const { rerender } = render(<ScoreChip score={91} />);
    expect(screen.getByText("91")).toBeDefined();
    rerender(<ScoreChip score={null} />);
    expect(screen.getByText("—")).toBeDefined();
  });
  it("GenreChips emphasizes matched genres", () => {
    render(<GenreChips genres={["Rock", "Pop"]} matched={new Set(["Rock"])} />);
    expect(screen.getByText("Rock")).toBeDefined();
    expect(screen.getByText("Pop")).toBeDefined();
  });
});
