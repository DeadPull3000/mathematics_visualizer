import { describe, expect, it } from "vitest";

import {
  addVertex, drawingBody, EMPTY_DRAWING, freeSpot, HEIGHT, MAX_DRAWN, moveVertex, neighbours, onEllipse, readDrawing, removeVertex, toggleEdge, WIDTH,
  type Drawing,
} from "./drawing";

const triangle = onEllipse([0, 1, 2], [[0, 1], [1, 2], [2, 0]]);

describe("editing a drawing", () => {
  it("numbers new vertices after the largest and keeps them on the canvas", () => {
    const drawing = addVertex(addVertex(removeVertex(triangle, 0), 100, 100), -50, 9_999);
    expect(drawing.vertices.map((v) => v.id)).toEqual([1, 2, 3, 4]);
    expect(drawing.vertices[3]).toEqual({ id: 4, x: 20, y: HEIGHT - 20 });
  });

  it("removes a vertex with its edges", () => {
    expect(removeVertex(triangle, 1).edges).toEqual([[2, 0]]);
  });

  it("joins and separates, whichever way round, and never makes a loop", () => {
    const cut = toggleEdge(triangle, 1, 0);
    expect(cut.edges).toHaveLength(2);
    expect(neighbours(cut, 2)).toEqual([1, 0]);
    expect(toggleEdge(cut, 0, 1).edges).toHaveLength(3);
    expect(toggleEdge(triangle, 1, 1)).toBe(triangle);
  });

  it("puts vertices added by keyboard where there is room, up to the limit", () => {
    let drawing: Drawing = EMPTY_DRAWING;
    for (let i = 0; i < MAX_DRAWN + 5; i++) drawing = addVertex(drawing, ...freeSpot(drawing));
    expect(drawing.vertices).toHaveLength(MAX_DRAWN);
    expect(new Set(drawing.vertices.map((v) => `${v.x},${v.y}`)).size).toBe(MAX_DRAWN);
  });
});

describe("reading and writing", () => {
  it("round-trips positions, isolated vertices and text labels", () => {
    const drawing = moveVertex(addVertex(onEllipse(["a", "b"], [["a", "b"]]), 300, 200), "a", 50, 60);
    expect(readDrawing(drawingBody(drawing).raw_data)).toEqual(drawing);
  });

  it("lays out a file that has no positions", () => {
    const drawing = readDrawing('{"nodes": [{"id": 0}, {"id": 1}], "links": [{"source": 0, "target": 1}]}')!;
    expect(drawing.edges).toEqual([[0, 1]]);
    for (const { x, y } of drawing.vertices) {
      expect(x).toBeGreaterThan(0);
      expect(x).toBeLessThan(WIDTH);
      expect(y).toBeGreaterThan(0);
    }
  });

  it("refuses what it cannot show", () => {
    const many = Array.from({ length: MAX_DRAWN + 1 }, (_, id) => ({ id }));
    for (const bad of [
      "", "null", "[]", '{"edges": []}', '{"nodes": [], "links": []}', '{"nodes": [null], "links": []}',
      '{"nodes": [{"id": 0}, {"id": 0}], "links": []}', '{"nodes": [{"id": {}}], "links": []}',
      '{"nodes": [{"id": 0}], "links": [{"source": 0, "target": 7}]}', '{"nodes": [{"id": 0}], "links": [null]}',
      '{"directed": true, "nodes": [{"id": 0}], "links": []}', JSON.stringify({ nodes: many, links: [] }),
    ]) expect(readDrawing(bad), bad).toBeNull();
  });
});
