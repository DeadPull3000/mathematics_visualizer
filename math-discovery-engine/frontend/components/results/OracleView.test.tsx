import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import type { ConjecturedLaw } from "@/lib/api";
import { OracleView } from "./OracleView";

const law = (patch: Partial<ConjecturedLaw>): ConjecturedLaw => ({
  kind: "linear", equation: "V - E = 1", coefficients: {}, max_residual: 0, training_samples: 70, held_out_samples: 30,
  graphs_tested: 1252, counterexample: null, ...patch,
});

it("says how each law was tested, and calls a refuted one false", () => {
  render(<OracleView oracle={{ conjectures: [], laws: [
    law({ equation: "surviving" }),
    law({ equation: "refuted", counterexample: { vertices: [0, 1], edges: [], invariants: {} } }),
  ] }} />);
  const [first, second] = screen.getAllByRole("listitem");
  expect(first).toHaveTextContent("Found on 70 graphs, then held on 30 others");
  expect(first).toHaveTextContent("No counterexample among all 1,252 graphs");
  expect(first).toHaveTextContent("not a proof");
  expect(second).toHaveTextContent("False in general. It fails for the graph with 2 vertices and no edges");
  expect(second).not.toHaveTextContent("No counterexample");
});

it("says so when nothing was found", () => {
  render(<OracleView oracle={{ conjectures: [], laws: [] }} />);
  expect(screen.getByText("No equation holds on all of these graphs.")).toBeInTheDocument();
});
