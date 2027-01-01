import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { EMPTY_DRAWING, onEllipse, type Drawing } from "@/lib/drawing";
import { GraphEditor, LIVE_DELAY_MS } from "./GraphEditor";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

function show(start: Drawing = EMPTY_DRAWING) {
  const latest = { drawing: start };
  const onLive = vi.fn(() => latest.drawing);
  function Harness() {
    const [drawing, setDrawing] = useState(start);
    return (
      <GraphEditor
        drawing={drawing}
        onChange={(next) => { latest.drawing = next; setDrawing(next); }}
        onLiveCompute={onLive}
        onScreen={{ nodes: [7, 8], edges: [[7, 8]] }}
        color="#D19E4A"
      />
    );
  }
  render(<Harness />);
  return { latest, onLive };
}
const vertex = (id: number) => screen.getByRole("button", { name: new RegExp(`^Vertex ${id},`) });
const press = (el: Element, key: string, init = {}) => fireEvent.keyDown(el, { key, ...init });
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
/** jsdom has no layout, so the canvas reports no size and the editor takes client coordinates as its own. */
const canvas = () => screen.getByRole("group", { name: "Drawing canvas" });
const tap = (el: Element) => {
  fireEvent.pointerDown(el, { button: 0 });
  fireEvent.pointerUp(canvas());
};

it("draws with the mouse: click to add, click two to join, drag to move", () => {
  const { latest } = show();
  fireEvent.pointerDown(canvas(), { button: 0, clientX: 100, clientY: 100 });
  fireEvent.pointerDown(canvas(), { button: 0, clientX: 200, clientY: 100 });
  expect(latest.drawing.vertices).toEqual([{ id: 0, x: 100, y: 100 }, { id: 1, x: 200, y: 100 }]);
  tap(vertex(0));
  tap(vertex(1));
  expect(latest.drawing.edges).toEqual([[0, 1]]);
  expect(vertex(0)).toHaveAccessibleName("Vertex 0, joined to 1");
  tap(vertex(1));
  tap(vertex(0));
  expect(latest.drawing.edges).toEqual([]);

  fireEvent.pointerDown(vertex(0), { button: 0 });
  fireEvent.pointerMove(canvas(), { clientX: 150, clientY: 180 });
  fireEvent.pointerUp(canvas());
  expect(latest.drawing.vertices[0]).toEqual({ id: 0, x: 150, y: 180 });
  expect(vertex(0)).toHaveAttribute("aria-pressed", "false"); // a drag does not choose
});

it("draws with the keyboard alone", () => {
  const { latest } = show();
  click("Add vertex");
  click("Add vertex");
  press(vertex(0), "Enter");
  press(vertex(1), " ");
  expect(latest.drawing.edges).toEqual([[0, 1]]);
  const before = latest.drawing.vertices[1].x;
  press(vertex(1), "ArrowRight");
  expect(latest.drawing.vertices[1].x).toBe(before + 10);
  press(vertex(1), "Delete");
  expect(latest.drawing).toMatchObject({ vertices: [{ id: 0 }], edges: [] });
});

it("undoes and redoes, by button and shortcut", () => {
  const { latest } = show(onEllipse([0, 1, 2], [[0, 1]]));
  const start = latest.drawing;
  click("Clear");
  expect(latest.drawing.vertices).toHaveLength(0);
  click("Undo");
  expect(latest.drawing).toEqual(start);
  press(vertex(0), "y", { ctrlKey: true });
  expect(latest.drawing.vertices).toHaveLength(0);
  press(canvas(), "z", { ctrlKey: true });
  expect(latest.drawing).toEqual(start);
  expect(screen.getByRole("button", { name: "Undo" })).toBeDisabled();
});

it("computes once after a burst of changes, and not for moves", () => {
  const { onLive } = show();
  act(() => vi.advanceTimersByTime(LIVE_DELAY_MS * 2));
  expect(onLive).not.toHaveBeenCalled(); // opening the editor changes nothing
  click("Add vertex");
  click("Add vertex");
  click("Add vertex");
  act(() => vi.advanceTimersByTime(LIVE_DELAY_MS));
  expect(onLive).toHaveBeenCalledTimes(1);
  expect(onLive.mock.results[0].value.vertices).toHaveLength(3); // the latest drawing
  press(vertex(0), "ArrowUp");
  act(() => vi.advanceTimersByTime(LIVE_DELAY_MS * 2));
  expect(onLive).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("checkbox", { name: "Compute as I draw" }));
  click("Add vertex");
  act(() => vi.advanceTimersByTime(LIVE_DELAY_MS * 2));
  expect(onLive).toHaveBeenCalledTimes(1);
});

it("starts from the graph on screen", () => {
  const { latest } = show();
  click("Edit the graph on screen");
  expect(latest.drawing.vertices.map((v) => v.id)).toEqual([7, 8]);
  expect(latest.drawing.edges).toEqual([[7, 8]]);
});
