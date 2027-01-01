import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";
import { Sidebar } from "./Sidebar";

const knot: Domain = { ...PLACEHOLDER_DOMAIN, id: "knot", label: "Knot Theory", subtitle: "Knots", icon: "∞", renderer: "knot-3d" };

describe("Sidebar", () => {
  it("lists the domains as a navigation landmark and marks the selected one", async () => {
    const onSelect = vi.fn();
    render(<Sidebar domains={[PLACEHOLDER_DOMAIN, knot]} status="ready" error={null} onRetry={vi.fn()} selected={PLACEHOLDER_DOMAIN} onSelect={onSelect} />);
    const nav = screen.getByRole("navigation", { name: /mathematical domains/i });
    expect(nav).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /combinatorics/i })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: /knot theory/i }));
    expect(onSelect).toHaveBeenCalledWith(knot);
  });

  it("shows loading, and an error with a retry", async () => {
    const onRetry = vi.fn();
    const { rerender } = render(<Sidebar domains={[]} status="loading" error={null} onRetry={onRetry} selected={PLACEHOLDER_DOMAIN} onSelect={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading domains");
    rerender(<Sidebar domains={[]} status="error" error="offline" onRetry={onRetry} selected={PLACEHOLDER_DOMAIN} onSelect={vi.fn()} />);
    expect(screen.getByRole("alert")).toHaveTextContent("offline");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
