import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PanelBoundary } from "./PanelBoundary";

let shouldThrow = true;
function Fragile() {
  if (shouldThrow) throw new Error("WebGL context lost");
  return <p>Rendered</p>;
}

describe("PanelBoundary", () => {
  it("replaces only the failing panel with its message, and recovers on retry", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined); // React logs caught render errors
    shouldThrow = true;
    render(
      <>
        <PanelBoundary title="The result view">
          <Fragile />
        </PanelBoundary>
        <p>Sibling panel</p>
      </>
    );
    expect(screen.getByRole("alert")).toHaveTextContent("The result view could not be shown.");
    expect(screen.getByRole("alert")).toHaveTextContent("WebGL context lost");
    expect(screen.getByText("Sibling panel")).toBeInTheDocument();
    shouldThrow = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("Rendered")).toBeInTheDocument();
  });
});
