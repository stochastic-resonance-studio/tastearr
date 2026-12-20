import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import GenreMultiSelect from "./GenreMultiSelect";

const GROUPS = [
  { macro: "Electronic", genres: ["ambient", "techno"] },
  { macro: "Hip Hop", genres: ["boom bap"] },
];

function open() { fireEvent.click(screen.getByRole("button", { name: /genres/i })); }

describe("GenreMultiSelect", () => {
  it("checking a macro emits macros only", () => {
    const onChange = vi.fn();
    render(<GenreMultiSelect macros="" genres="" groups={GROUPS} onChange={onChange} />);
    open();
    fireEvent.click(screen.getByLabelText(/all Electronic/i));
    expect(onChange).toHaveBeenCalledWith({ macros: "Electronic", genres: "" });
  });

  it("expanding a macro and checking a child emits genres only", () => {
    const onChange = vi.fn();
    render(<GenreMultiSelect macros="" genres="" groups={GROUPS} onChange={onChange} />);
    open();
    fireEvent.click(screen.getByRole("button", { name: /toggle Electronic/i }));
    fireEvent.click(screen.getByLabelText("techno"));
    expect(onChange).toHaveBeenCalledWith({ macros: "", genres: "techno" });
  });

  it("search filters children", () => {
    render(<GenreMultiSelect macros="" genres="" groups={GROUPS} onChange={() => {}} />);
    open();
    fireEvent.change(screen.getByLabelText(/search genres/i), { target: { value: "boom" } });
    expect(screen.getByLabelText("boom bap")).toBeDefined();
    expect(screen.queryByLabelText("techno")).toBeNull();
  });

  it("count badge counts macros + genres, and a chip × removes the right one", () => {
    const onChange = vi.fn();
    render(<GenreMultiSelect macros="Electronic" genres="techno" groups={GROUPS} onChange={onChange} />);
    expect(screen.getByRole("button", { name: /genres.*2/i })).toBeDefined();
    open();
    fireEvent.click(screen.getByRole("button", { name: /remove Electronic/i }));
    expect(onChange).toHaveBeenCalledWith({ macros: "", genres: "techno" });
  });
});
