import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import LidarrPill from "./LidarrPill";

describe("LidarrPill", () => {
  it("shows 'In library' when downloaded", () => {
    render(<LidarrPill state="downloaded" />);
    expect(screen.getByText("In library")).toBeDefined();
  });

  it("shows 'In Lidarr' when wanted", () => {
    render(<LidarrPill state="wanted" />);
    expect(screen.getByText("In Lidarr")).toBeDefined();
  });

  it("renders nothing when absent or undefined", () => {
    const { container: a } = render(<LidarrPill state="absent" />);
    expect(a.firstChild).toBeNull();
    const { container: b } = render(<LidarrPill />);
    expect(b.firstChild).toBeNull();
  });
});
