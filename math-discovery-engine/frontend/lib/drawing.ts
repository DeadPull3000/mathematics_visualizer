/** Graphs drawn by hand: the editor's data and the operations on it. Every operation returns a new drawing. */

import type { MathRequest } from "@/lib/api";
import type { GraphEdge, GraphNode } from "@/lib/graph-text";

export const WIDTH = 800;
export const HEIGHT = 340;
/** Room for a vertex's circle at the border. */
const MARGIN = 20;
/** More than this cannot be told apart on the canvas. */
export const MAX_DRAWN = 60;

export interface Vertex {
  id: GraphNode;
  x: number;
  y: number;
}

export interface Drawing {
  vertices: Vertex[];
  edges: [GraphNode, GraphNode][];
}

export const EMPTY_DRAWING: Drawing = { vertices: [], edges: [] };

const clamp = (value: number, max: number) => Math.round(Math.min(max - MARGIN, Math.max(MARGIN, value)));
const joins = ([u, v]: GraphEdge, a: GraphNode, b: GraphNode) => (u === a && v === b) || (u === b && v === a);

export function addVertex(drawing: Drawing, x: number, y: number): Drawing {
  if (drawing.vertices.length >= MAX_DRAWN) return drawing;
  const numbers = drawing.vertices.map((v) => v.id).filter((id): id is number => typeof id === "number");
  const id = numbers.length === 0 ? 0 : Math.max(...numbers) + 1;
  return { ...drawing, vertices: [...drawing.vertices, { id, x: clamp(x, WIDTH), y: clamp(y, HEIGHT) }] };
}

/** The point of a coarse grid that is farthest from every vertex: where to put one added without a mouse. */
export function freeSpot({ vertices }: Drawing): [number, number] {
  let best: [number, number] = [WIDTH / 2, HEIGHT / 2];
  if (vertices.length === 0) return best;
  let clearance = -1;
  for (let x = 50; x < WIDTH; x += 50) {
    for (let y = 40; y < HEIGHT; y += 40) {
      const nearest = Math.min(...vertices.map((v) => (v.x - x) ** 2 + (v.y - y) ** 2));
      if (nearest > clearance) [clearance, best] = [nearest, [x, y]];
    }
  }
  return best;
}

export function moveVertex(drawing: Drawing, id: GraphNode, x: number, y: number): Drawing {
  return { ...drawing, vertices: drawing.vertices.map((v) => (v.id === id ? { id, x: clamp(x, WIDTH), y: clamp(y, HEIGHT) } : v)) };
}

export function removeVertex(drawing: Drawing, id: GraphNode): Drawing {
  return {
    vertices: drawing.vertices.filter((v) => v.id !== id),
    edges: drawing.edges.filter((edge) => !edge.includes(id)),
  };
}

/** Joins two vertices, or separates them if they are joined. */
export function toggleEdge(drawing: Drawing, a: GraphNode, b: GraphNode): Drawing {
  if (a === b) return drawing;
  const rest = drawing.edges.filter((edge) => !joins(edge, a, b));
  return { ...drawing, edges: rest.length < drawing.edges.length ? rest : [...drawing.edges, [a, b]] };
}

export const neighbours = (drawing: Drawing, id: GraphNode): GraphNode[] =>
  drawing.edges.filter((edge) => edge.includes(id)).map(([u, v]) => (u === id ? v : u));

/** A graph without positions, laid out on an ellipse. */
export function onEllipse(nodes: GraphNode[], edges: GraphEdge[]): Drawing {
  return {
    vertices: nodes.map((id, i) => {
      const angle = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
      return {
        id,
        x: clamp(WIDTH / 2 + (WIDTH / 2 - 60) * Math.cos(angle), WIDTH),
        y: clamp(HEIGHT / 2 + (HEIGHT / 2 - 40) * Math.sin(angle), HEIGHT),
      };
    }),
    edges: edges.map(([u, v]) => [u, v]),
  };
}

/** The request for a drawing. The positions go along, so that saved and shared drawings look the same again. */
export function drawingBody(drawing: Drawing): MathRequest {
  return {
    input_type: "json",
    raw_data: JSON.stringify({
      directed: false,
      multigraph: false,
      graph: {},
      nodes: drawing.vertices,
      links: drawing.edges.map(([source, target]) => ({ source, target })),
    }),
  };
}

const isNode = (value: unknown): value is GraphNode => typeof value === "string" || Number.isSafeInteger(value);

/** The drawing in node-link JSON, or null if the editor cannot show it as it is. The text is not trusted. */
export function readDrawing(text: string): Drawing | null {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return null;
  }
  const { nodes, links, directed, multigraph } = (data ?? {}) as Record<string, unknown>;
  if (!Array.isArray(nodes) || !Array.isArray(links) || directed || multigraph) return null;
  if (nodes.length === 0 || nodes.length > MAX_DRAWN) return null;
  const ids: unknown[] = nodes.map((node) => node?.id);
  const known = new Set(ids);
  if (!ids.every(isNode) || known.size !== ids.length) return null;
  let drawing: Drawing = { vertices: [], edges: [] };
  for (const link of links) {
    const [u, v] = [link?.source, link?.target];
    if (!known.has(u) || !known.has(v) || u === v || drawing.edges.some((edge) => joins(edge, u, v))) return null;
    drawing.edges.push([u, v]);
  }
  const placed = nodes.every((node) => Number.isFinite(node.x) && Number.isFinite(node.y));
  drawing = placed
    ? { ...drawing, vertices: nodes.map(({ id, x, y }) => ({ id, x: clamp(x, WIDTH), y: clamp(y, HEIGHT) })) }
    : onEllipse(ids, drawing.edges);
  return drawing;
}
