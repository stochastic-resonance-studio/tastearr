import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import LoginGate from "./LoginGate";

beforeEach(() => {
  localStorage.removeItem("appPassword");
});

describe("LoginGate", () => {
  it("renders children when verifyAuth resolves true", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({}), { status: 200 })
    );
    render(
      <LoginGate>
        <div>Protected content</div>
      </LoginGate>
    );
    await waitFor(() => expect(screen.getByText("Protected content")).toBeDefined());
  });

  it("shows password form when verifyAuth throws AuthError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({}), { status: 401 })
    );
    render(
      <LoginGate>
        <div>Protected content</div>
      </LoginGate>
    );
    await waitFor(() => expect(screen.getByText("Unlock")).toBeDefined());
    expect(screen.getByLabelText("Password")).toBeDefined();
    expect(screen.queryByText("Protected content")).toBeNull();
  });

  it("shows password form when verifyAuth rejects with a generic error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("network down"));
    render(
      <LoginGate>
        <div>Protected content</div>
      </LoginGate>
    );
    await waitFor(() => expect(screen.getByText("Unlock")).toBeDefined());
    expect(screen.getByLabelText("Password")).toBeDefined();
    expect(screen.queryByText("Protected content")).toBeNull();
  });
});
