/** Graphs as request bodies, and homology groups as text. */

import type { MathRequest } from "@/lib/api";

export type GraphNode = string | number;
export type GraphEdge = GraphNode[];

/** NetworkX node-link JSON, which unlike an edge list can hold isolated vertices. */
export function nodeLinkText(nodes: GraphNode[], edges: GraphEdge[]): string {
  return JSON.stringify({
    directed: false,
    multigraph: false,
    graph: {},
    nodes: nodes.map((id) => ({ id })),
    links: edges.map(([source, target]) => ({ source, target })),
  });
}

/** Whether an edge list can name this vertex and get the same label back. */
const plainLabel = (id: GraphNode) => typeof id === "number" || (/^[^\s,#]+$/.test(id) && !/^[+-]?[\d_]+$/.test(id));

/** The request for a graph: a readable edge list where one says everything, node-link JSON otherwise. */
export function graphBody(nodes: GraphNode[], edges: GraphEdge[]): MathRequest {
  const touched = new Set(edges.flat());
  if (edges.length > 0 && nodes.every((id) => touched.has(id) && plainLabel(id))) {
    return { input_type: "edge_list", raw_data: edges.map(([u, v]) => `${u} ${v}`).join("\n") };
  }
  return { input_type: "json", raw_data: nodeLinkText(nodes, edges) };
}

const SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹";

/** A finitely generated abelian group, e.g. "ℤ² ⊕ ℤ/2" for rank 2 and invariant factor 2. */
export function groupText(rank: number, torsion: readonly (number | string)[] = []): string {
  const free = rank === 0 ? [] : [rank === 1 ? "ℤ" : `ℤ${String(rank).replace(/\d/g, (d) => SUPERSCRIPTS[Number(d)])}`];
  const summands = [...free, ...torsion.map((factor) => `ℤ/${factor}`)];
  return summands.length === 0 ? "0" : summands.join(" ⊕ ");
}
