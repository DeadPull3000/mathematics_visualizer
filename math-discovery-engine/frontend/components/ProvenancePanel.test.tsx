import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Provenance } from "@/lib/api";
import { ProvenancePanel } from "./ProvenancePanel";

const provenance: Provenance = {
  algorithm: "Everything, separately",
  exactness: "numeric",
  seed: 0,
  seconds: 0.0123,
  libraries: { numpy: "2.1.3" },
  status: "partial",
  parts: {
    spectrum: { algorithm: "eigvalsh", exactness: "numeric", error_bound: 1.5e-9, complexity: "O(n^3)" },
    homology: { algorithm: "ranks", exactness: "exact", parts: { betti_1: { algorithm: "Euler", exactness: "exact", note: "Only for graphs." } } },
  },
};

describe("ProvenancePanel", () => {
  it("shows exactness, incompleteness and the seed, zero included", async () => {
    const onKeepSeed = vi.fn();
    render(<ProvenancePanel provenance={provenance} onKeepSeed={onKeepSeed} />);
    expect(screen.getAllByText("Numeric")[0]).toBeVisible();
    expect(screen.getByText("Incomplete")).toBeVisible();
    expect(screen.getByTestId("result-seed")).toHaveTextContent("0");
    await userEvent.click(screen.getByRole("button", { name: "Keep this seed" }));
    expect(onKeepSeed).toHaveBeenCalledWith(0);
  });

  it("opens to the details of every part, nested ones included", async () => {
    render(<ProvenancePanel provenance={provenance} />);
    expect(screen.queryByRole("button", { name: "Keep this seed" })).toBeNull();
    expect(screen.getByText("eigvalsh")).not.toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "How this was computed" }));
    expect(screen.getByText("eigvalsh")).toBeVisible();
    expect(screen.getByText("Cost O(n^3) · error at most 1.5e-9")).toBeVisible();
    expect(screen.getByText("homology › betti 1")).toBeVisible();
    expect(screen.getByText("Only for graphs.")).toBeVisible();
    expect(screen.getByText("Computed in 12 ms · numpy 2.1.3")).toBeVisible();
  });
});
