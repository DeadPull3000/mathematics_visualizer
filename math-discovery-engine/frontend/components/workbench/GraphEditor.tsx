"use client";

import { useEffect, useEffectEvent, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import {
  addVertex, EMPTY_DRAWING, freeSpot, HEIGHT, MAX_DRAWN, moveVertex, neighbours, onEllipse, removeVertex, toggleEdge, WIDTH,
  type Drawing,
} from "@/lib/drawing";
import type { GraphEdge, GraphNode } from "@/lib/graph-text";

/** Wait this long after the last change before computing, so that a burst of clicks makes one request. */
export const LIVE_DELAY_MS = 400;
const RADIUS = 13;
const STEP = 10;

export interface GraphEditorProps {
  drawing: Drawing;
  onChange: (drawing: Drawing) => void;
  /** Computes the drawing, leaving the current result on screen meanwhile. */
  onLiveCompute: () => void;
  /** The graph on screen, offered as a starting point. */
  onScreen: { nodes: GraphNode[]; edges: GraphEdge[] } | null;
  color: string;
}

const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] };
const button = { background: "#0F1113", border: "1px solid #2C3133", borderRadius: 6, color: "#E6E4DF", fontSize: 11, padding: "5px 10px", cursor: "pointer" } as const;

export function GraphEditor({ drawing, onChange, onLiveCompute, onScreen, color }: GraphEditorProps) {
  const svg = useRef<SVGSVGElement>(null);
  const [past, setPast] = useState<Drawing[]>([]);
  const [future, setFuture] = useState<Drawing[]>([]);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [drag, setDrag] = useState<{ id: GraphNode; x: number; y: number; moved: boolean } | null>(null);
  const [live, setLive] = useState(true);
  /** Counts changes of the graph itself; moving a vertex is not one. */
  const [changes, setChanges] = useState(0);

  const compute = useEffectEvent(() => {
    if (live && drawing.vertices.length > 0) onLiveCompute();
  });
  useEffect(() => {
    if (changes === 0) return;
    const timer = setTimeout(() => compute(), LIVE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [changes]);

  const show = (next: Drawing) => {
    if (next.edges !== drawing.edges || next.vertices.length !== drawing.vertices.length) setChanges((n) => n + 1);
    if (selected !== null && !next.vertices.some((v) => v.id === selected)) setSelected(null);
    onChange(next);
  };
  const edit = (next: Drawing) => {
    if (next === drawing) return;
    setPast([...past, drawing]);
    setFuture([]);
    show(next);
  };
  const undo = () => {
    const previous = past.at(-1);
    if (!previous) return;
    setPast(past.slice(0, -1));
    setFuture([drawing, ...future]);
    show(previous);
  };
  const redo = () => {
    const [next, ...rest] = future;
    if (!next) return;
    setPast([...past, drawing]);
    setFuture(rest);
    show(next);
  };

  /** Choosing one vertex and then another joins them, or separates them if they are joined. */
  const choose = (id: GraphNode) => {
    if (selected === null || selected === id) {
      setSelected(selected === id ? null : id);
    } else {
      edit(toggleEdge(drawing, selected, id));
      setSelected(null);
    }
  };

  const toCanvas = (event: { clientX: number; clientY: number }): [number, number] => {
    const box = svg.current!.getBoundingClientRect();
    return [((event.clientX - box.left) * WIDTH) / (box.width || WIDTH), ((event.clientY - box.top) * HEIGHT) / (box.height || HEIGHT)];
  };
  // Not a click handler: the click after a drag also lands on the canvas, which has captured the pointer by then.
  const onCanvasDown = (event: PointerEvent) => {
    if (event.target !== svg.current || event.button !== 0) return;
    if (selected !== null) setSelected(null);
    else edit(addVertex(drawing, ...toCanvas(event)));
  };
  const onPointerMove = (event: PointerEvent) => {
    if (!drag) return;
    const [x, y] = toCanvas(event);
    const start = drawing.vertices.find((v) => v.id === drag.id);
    if (!start) return;
    setDrag({ id: drag.id, x, y, moved: drag.moved || Math.hypot(x - start.x, y - start.y) > 5 });
  };
  const onPointerUp = () => {
    if (!drag) return;
    if (drag.moved) edit(moveVertex(drawing, drag.id, drag.x, drag.y));
    else choose(drag.id);
    setDrag(null);
  };
  const onVertexKey = (event: KeyboardEvent, id: GraphNode) => {
    const vertex = drawing.vertices.find((v) => v.id === id)!;
    const arrow = ARROWS[event.key];
    if (event.key === "Enter" || event.key === " ") choose(id);
    else if (event.key === "Delete" || event.key === "Backspace") edit(removeVertex(drawing, id));
    else if (event.key === "Escape") setSelected(null);
    else if (arrow) edit(moveVertex(drawing, id, vertex.x + arrow[0], vertex.y + arrow[1]));
    else return;
    event.preventDefault();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    const key = event.key.toLowerCase();
    if (key === "z" && !event.shiftKey) undo();
    else if (key === "y" || (key === "z" && event.shiftKey)) redo();
    else return;
    event.preventDefault();
  };

  const shown = drag?.moved ? moveVertex(drawing, drag.id, drag.x, drag.y) : drawing;
  const at = new Map(shown.vertices.map((v) => [v.id, v]));
  const full = drawing.vertices.length >= MAX_DRAWN;
  const canLoad = onScreen !== null && onScreen.nodes.length > 0 && onScreen.nodes.length <= MAX_DRAWN;

  return (
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions -- only catches undo and redo from the controls inside
    <div onKeyDown={onKeyDown} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <p id="graph-editor-help" style={{ color: "#989C9E", fontSize: 11, lineHeight: 1.6, margin: 0 }}>
        Click the canvas to add a vertex, and drag to move one. Click two vertices to join them, or to separate them if they
        are joined. By keyboard: Tab to a vertex, Enter to choose it, arrows to move it, Delete to remove it.
      </p>
      <div role="toolbar" aria-label="Drawing tools" style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
        <button type="button" style={button} disabled={full} onClick={() => edit(addVertex(drawing, ...freeSpot(drawing)))}>Add vertex</button>
        <button type="button" style={button} disabled={selected === null} onClick={() => selected !== null && edit(removeVertex(drawing, selected))}>Delete vertex</button>
        <button type="button" style={button} disabled={past.length === 0} onClick={undo}>Undo</button>
        <button type="button" style={button} disabled={future.length === 0} onClick={redo}>Redo</button>
        <button type="button" style={button} disabled={drawing.vertices.length === 0} onClick={() => edit(EMPTY_DRAWING)}>Clear</button>
        {canLoad && (
          <button type="button" style={button} onClick={() => edit(onEllipse(onScreen.nodes, onScreen.edges))}>Edit the graph on screen</button>
        )}
        <label style={{ marginLeft: "auto", color: "#C9CCCD", fontSize: 11, display: "flex", alignItems: "center", gap: 6 }}>
          <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} />
          Compute as I draw
        </label>
      </div>
      { }
      <svg
        ref={svg}
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="group"
        aria-label="Drawing canvas"
        aria-describedby="graph-editor-help"
        onPointerDown={onCanvasDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => setDrag(null)}
        style={{ width: "100%", aspectRatio: `${WIDTH} / ${HEIGHT}`, background: "#111315", border: "1px solid #2C3133", borderRadius: 10, cursor: "crosshair", touchAction: "none" }}
      >
        {shown.edges.map(([u, v]) => {
          const [a, b] = [at.get(u)!, at.get(v)!];
          return <line key={JSON.stringify([u, v])} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#989C9E" strokeWidth={2} pointerEvents="none" />;
        })}
        {shown.vertices.map(({ id, x, y }) => {
          const isSelected = id === selected;
          const joined = neighbours(drawing, id);
          return (
            <g
              key={JSON.stringify(id)}
              role="button"
              tabIndex={0}
              aria-pressed={isSelected}
              aria-label={`Vertex ${id}, ${joined.length === 0 ? "not joined to any" : `joined to ${joined.join(", ")}`}`}
              className="graph-editor-vertex"
              onPointerDown={(event) => {
                if (event.button !== 0) return;
                svg.current?.setPointerCapture?.(event.pointerId);
                setDrag({ id, x, y, moved: false });
              }}
              onKeyDown={(event) => onVertexKey(event, id)}
              style={{ cursor: "pointer" }}
            >
              <circle cx={x} cy={y} r={RADIUS} fill={isSelected ? color : "#1C1F21"} stroke={color} strokeWidth={2} />
              <text x={x} y={y} dy="0.35em" textAnchor="middle" fontSize={11} fontWeight={700} fill={isSelected ? "#141617" : "#E6E4DF"} pointerEvents="none">
                {String(id).length > 3 ? `${String(id).slice(0, 2)}…` : id}
              </text>
            </g>
          );
        })}
        {drawing.vertices.length === 0 && (
          <text x={WIDTH / 2} y={HEIGHT / 2} textAnchor="middle" fontSize={14} fill="#989C9E" pointerEvents="none">Click anywhere to start</text>
        )}
      </svg>
      {full && <p role="status" style={{ color: "#D19E4A", fontSize: 11, margin: 0 }}>The canvas holds at most {MAX_DRAWN} vertices. Use an edge list for larger graphs.</p>}
    </div>
  );
}
