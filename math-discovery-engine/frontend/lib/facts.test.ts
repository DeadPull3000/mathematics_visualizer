import { describe, expect, it } from "vitest";

import type { MathResponse } from "@/lib/api";
import { differs, factsOf, factText, numeric } from "./facts";

const graph = (topology: object) =>
  ({ metadata: { num_nodes: 3, is_planar: null }, topology: { laplacian_eigenvalues: [0, 1, 3], ...topology } }) as unknown as MathResponse;
const value = (result: unknown, label: string, kind: Parameters<typeof factsOf>[0] = "graph-3d") =>
  factsOf(kind, result).find((f) => f.label === label)?.value;

describe("facts", () => {
  it("tell “not computed” from “there is none”", () => {
    const tree = graph({ betti_numbers: null, graph_family: { girth: null } });
    expect(value(tree, "Girth")).toBe("none");
    expect(value(tree, "Loops β₁")).toBeUndefined();
    expect(value(tree, "Planar")).toBeUndefined();
    expect(value(graph({ betti_numbers: [1, 0, 0], torsion: [[], [2], []] }), "H₁ over ℤ")).toBe("ℤ/2");
  });

  it("read any other domain from its fields", () => {
    const facts = factsOf("invariants-table", {
      spanning_trees: "2000", chromatic_number: null, note: "x", provenance: {}, _latencyMs: 3,
      characteristic_polynomial: { coefficients: ["1", "0", "-3"] }, rows: [1],
    });
    expect(facts).toEqual([
      { label: "Spanning trees", value: "2000" },
      { label: "Chromatic number", value: undefined },
      { label: "Characteristic polynomial, coefficients", value: "1, 0, -3" },
    ]);
  });

  it("are none for samples", () => expect(factsOf("dataset", [])).toEqual([]));

  it("plot numbers, and integers sent as text", () => {
    expect(["2000", 1.5, "none", true, undefined, "1, 2", NaN].map((v) => numeric(v as never))).toEqual([2000, 1.5, null, null, null, null, null]);
  });

  it("differ only where known values disagree", () => {
    expect(differs([1, 1 + 1e-12])).toBe(false);
    expect(differs([1, undefined, 1])).toBe(false);
    expect(differs([undefined, 1, 2])).toBe(true);
    expect(differs([3, "none"])).toBe(true);
    expect([undefined, true, 1234, 0.123456789, "ℤ"].map(factText)).toEqual(["—", "yes", "1,234", "0.123457", "ℤ"]);
  });
});
