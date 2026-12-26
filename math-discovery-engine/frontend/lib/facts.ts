/** The invariants of a result as a flat list, for comparing results and for plotting them over a sweep. */

import type { AlgebraicResponse, CircuitResponse, KnotResponse, ManifoldResponse, MathResponse } from "@/lib/api";
import { groupText } from "@/lib/graph-text";
import type { RendererKind } from "@/types/domain";

/** undefined: not computed. "none": there is none (the girth of a tree). */
export type FactValue = number | string | boolean | undefined;

export interface Fact {
  label: string;
  value: FactValue;
}

const orNone = (value: number | null | undefined): FactValue => (value === null ? "none" : value);
const list = (values: readonly (number | string)[] | undefined): FactValue => values?.join(", ");

function graphFacts({ metadata: m, topology: t }: MathResponse): Fact[] {
  const betti = t.betti_numbers ?? undefined;
  const family = t.graph_family;
  const spectrum = t.laplacian_eigenvalues;
  return [
    { label: "Vertices", value: m.num_nodes },
    { label: "Edges", value: m.num_edges },
    { label: "Components β₀", value: m.num_connected_components },
    { label: "Loops β₁", value: betti?.[1] },
    { label: "Voids β₂", value: betti?.[2] },
    { label: "H₁ over ℤ", value: betti && groupText(betti[1] ?? 0, t.torsion?.[1]) },
    { label: "Triangles", value: betti && t.triangles?.length },
    { label: "Density", value: m.density },
    { label: "Planar", value: m.is_planar ?? undefined },
    { label: "Bipartite", value: family?.is_bipartite },
    { label: "Eulerian", value: family?.is_eulerian },
    { label: "Chordal", value: family?.is_chordal ?? undefined },
    { label: "Degree, if regular", value: family && orNone(family.regular_degree) },
    { label: "Girth", value: family && orNone(family.girth) },
    { label: "Diameter", value: family && orNone(family.diameter) },
    { label: "Clustering", value: family?.clustering_coefficient },
    { label: "Algebraic connectivity λ₂", value: t.algebraic_connectivity },
    { label: "Largest Laplacian eigenvalue", value: spectrum.at(-1) },
    { label: "Normalised spectral gap", value: t.spectral_gap },
    { label: "Laplacian spectrum", value: list(spectrum) },
    { label: "Mean Ricci curvature", value: t.ricci_curvature?.average_curvature },
  ];
}

function knotFacts(k: KnotResponse): Fact[] {
  return [
    { label: "Crossing number", value: k.invariants.crossing_number },
    { label: "Genus", value: k.genus },
    { label: "Bridge index", value: k.bridge_index },
    { label: "Alexander polynomial", value: k.alexander_polynomial },
    { label: "Writhe", value: k.invariants.writhe },
  ];
}

function surfaceFacts({ invariants: i }: ManifoldResponse): Fact[] {
  return [
    { label: "Euler characteristic", value: i.euler_characteristic },
    { label: "Mesh vertices", value: i.vertices },
    { label: "Mesh edges", value: i.edges },
  ];
}

function varietyFacts(v: AlgebraicResponse): Fact[] {
  const known = v.symbolic_status === "complete";
  return [
    { label: "Singular points", value: known ? v.exact_singularities?.length : undefined },
    { label: "Gröbner basis", value: known ? list(v.grobner_basis) : undefined },
    { label: "Hessian determinant", value: v.hessian_determinant || undefined },
    { label: "Mesh vertices", value: v.invariants.num_vertices },
    { label: "Mesh faces", value: v.invariants.num_faces },
  ];
}

function circuitFacts({ invariants: i }: CircuitResponse): Fact[] {
  return [
    { label: "Depth", value: i.depth },
    { label: "Gates", value: i.num_gates },
    { label: "Variables", value: i.num_vars },
    { label: "Largest fan-in", value: i.max_fan_in },
  ];
}

const HIDDEN = new Set(["provenance", "note", "status"]);
const words = (name: string) => name.charAt(0).toUpperCase() + name.slice(1).replace(/_/g, " ");

/** Any other domain: its scalar fields, and the factored form of its polynomials. */
function genericFacts(result: Record<string, unknown>): Fact[] {
  return Object.entries(result).flatMap(([name, value]): Fact[] => {
    if (HIDDEN.has(name) || name.startsWith("_")) return [];
    const label = words(name);
    if (value === null) return [{ label, value: undefined }];
    if (typeof value === "number" || typeof value === "boolean" || typeof value === "string") return [{ label, value }];
    const coefficients = (value as { coefficients?: unknown }).coefficients;
    if (Array.isArray(coefficients)) return [{ label: `${label}, coefficients`, value: coefficients.join(", ") }];
    return [];
  });
}

/** Empty for a view whose result has no invariants to compare (samples and pairs of graphs). */
export function factsOf(renderer: RendererKind, result: unknown): Fact[] {
  switch (renderer) {
    case "graph-3d":
      return graphFacts(result as MathResponse);
    case "knot-3d":
      return knotFacts(result as KnotResponse);
    case "surface-mesh":
      return surfaceFacts(result as ManifoldResponse);
    case "isosurface":
      return varietyFacts(result as AlgebraicResponse);
    case "circuit-dag":
      return circuitFacts(result as CircuitResponse);
    case "invariants-table":
      return genericFacts(result as Record<string, unknown>);
    default:
      return [];
  }
}

/** The value as a number to plot, or null. The API sends large integers as text; beyond 2^53 a plot is still right to 15 digits. */
export function numeric(value: FactValue): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  return typeof value === "string" && /^-?\d+$/.test(value) ? Number(value) : null;
}

export function factText(value: FactValue): string {
  if (value === undefined) return "—";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") return Number.isInteger(value) ? value.toLocaleString("en") : String(Number(value.toPrecision(6)));
  return value;
}

/** Whether known values disagree. Values that were not computed say nothing either way. */
export function differs(values: readonly FactValue[]): boolean {
  const known = values.filter((v) => v !== undefined);
  return known.some((v) =>
    typeof v === "number" && typeof known[0] === "number"
      ? Math.abs(v - known[0]) > 1e-9 * Math.max(1, Math.abs(v))
      : v !== known[0]
  );
}
