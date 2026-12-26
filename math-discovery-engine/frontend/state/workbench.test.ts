import { describe, expect, it } from "vitest";

import type { MathResponse } from "@/lib/api";
import {
  computationLabel,
  edgesAfterCut,
  initialState,
  replayRequest,
  slotFor,
  workbenchReducer,
  type Action,
  type Computation,
  type WorkbenchState,
} from "./workbench";

const graphResult = (edges: (string | number)[][]) => ({ edges, nodes: [] }) as unknown as MathResponse;

const run = (...actions: Parameters<typeof workbenchReducer>[1][]): WorkbenchState =>
  actions.reduce(workbenchReducer, initialState);

describe("workbench reducer", () => {
  it("keeps what the user typed when switching domains, but clears results, errors and the ledger", () => {
    const state = run(
      { type: "input", slice: "knot", patch: { formula: "T_5_2" } },
      { type: "computeSucceeded", slot: "knot-3d", result: { nodes: [] }, ledger: "Knot", now: 1 },
      { type: "computeFailed", failure: { message: "nope", status: 400 } },
      { type: "selectDomain", domainId: "variety" }
    );
    expect(state.domainId).toBe("variety");
    expect(state.inputs.knot.formula).toBe("T_5_2");
    expect(state.results).toEqual({});
    expect(state.error).toBeNull();
    expect(state.history).toEqual([]);
  });

  it("selecting a generic domain loads its form values", () => {
    const state = run({ type: "selectDomain", domainId: "polynomials", genericInput: { raw_data: "C_7" } });
    expect(state.inputs.generic).toEqual({ raw_data: "C_7" });
  });

  it("a computation clears its own slot only, and a success starts the ledger", () => {
    let state = run(
      { type: "computeSucceeded", slot: "knot-3d", result: { k: 1 }, now: 1 },
      { type: "computeSucceeded", slot: "isosurface", result: { v: 1 }, now: 1 },
      { type: "computeStarted", slot: "knot-3d" }
    );
    expect(state.results["knot-3d"]).toBeUndefined();
    expect(state.results.isosurface).toEqual({ v: 1 });
    state = workbenchReducer(state, { type: "computeSucceeded", slot: "knot-3d", result: { k: 2 }, ledger: "Knot: T_3_2", now: 7 });
    expect(state.history).toEqual([{ id: "7", type: "genesis", detail: "Knot: T_3_2" }]);
  });

  it("a recomputation can keep the result on screen", () => {
    const state = run(
      { type: "computeSucceeded", slot: "graph-3d", result: graphResult([[0, 1]]), ledger: "g", now: 1 },
      { type: "computeStarted", slot: "graph-3d", keep: true }
    );
    expect(state.results["graph-3d"]).toBeDefined();
  });

  it("records edge cuts, refuses to cut the last edge, and keeps the cuts through the recomputation", () => {
    let state = run({ type: "computeSucceeded", slot: "graph-3d", result: graphResult([[0, 1], [1, 2]]), ledger: "g", now: 1 });
    expect(state.graph.currentEdges).toEqual([[0, 1], [1, 2]]);
    state = workbenchReducer(state, { type: "edgeCut", source: "2", target: "1", now: 2 });
    expect(state.graph).toEqual({ currentEdges: [[0, 1]], deletedEdges: [["2", "1"]], perturbations: 1 });
    expect(state.history.at(-1)).toEqual({ id: "2", type: "cut", detail: "Cut (2, 1)" });
    expect(workbenchReducer(state, { type: "edgeCut", source: "0", target: "1", now: 3 })).toBe(state);
    // The server's answer for the cut graph (no ledger): the cuts stay recorded.
    state = workbenchReducer(state, { type: "computeSucceeded", slot: "graph-3d", result: graphResult([[0, 1]]), now: 4 });
    expect(state.graph.perturbations).toBe(1);
    expect(state.graph.deletedEdges).toEqual([["2", "1"]]);
  });

  it("records each surface vertex cut once", () => {
    let state = run({ type: "surfaceNodeCut", nodeId: 4, now: 1 });
    state = workbenchReducer(state, { type: "surfaceNodeCut", nodeId: 4, now: 2 });
    expect(state.deletedSurfaceNodes).toEqual([4]);
    expect(state.history).toHaveLength(1);
    // A fresh surface computation starts with the whole mesh again.
    expect(workbenchReducer(state, { type: "computeStarted", slot: "surface-mesh" }).deletedSurfaceNodes).toEqual([]);
    expect(workbenchReducer(state, { type: "computeStarted", slot: "surface-mesh", keep: true }).deletedSurfaceNodes).toEqual([4]);
  });

  it("streams samples into the dataset", () => {
    const sample = { id: 0 } as never;
    let state = run({ type: "streamStarted", total: 2 }, { type: "streamSample", sample, current: 1, total: 2 });
    expect(state.results.dataset).toEqual([sample]);
    expect(state.stream).toEqual({ current: 1, total: 2 });
    state = workbenchReducer(state, { type: "streamFinished", ledger: "Streamed 2 graphs", now: 5 });
    expect(state.stream).toBeNull();
    expect(state.history[0].detail).toBe("Streamed 2 graphs");
  });

  it("a cut also cuts the drawing it came from", () => {
    const drawing = { vertices: [0, 1, 2].map((id) => ({ id, x: 50, y: 50 })), edges: [[0, 1], [1, 2]] as [number, number][] };
    const drawn = run(
      { type: "input", slice: "graph", patch: { mode: "draw", drawing } },
      { type: "computeSucceeded", slot: "graph-3d", result: { edges: drawing.edges }, ledger: "x", now: 1 },
      { type: "edgeCut", source: "2", target: "1", now: 2 }
    );
    expect(drawn.inputs.graph.drawing.edges).toEqual([[0, 1]]);
    expect(drawn.graph.currentEdges).toEqual([[0, 1]]);
  });

  it("pins survive switching domains, up to a limit in each", () => {
    const pin = (id: string, domainId = "graph") => ({ type: "pin", pin: { id, domainId, request: {}, label: id, facts: [] } }) satisfies Action;
    const pinned = run(...["a", "b", "c", "d", "e"].map((id) => pin(id)), pin("k", "knot"), { type: "selectDomain", domainId: "knot" }, { type: "unpin", id: "b" });
    expect(pinned.pins.map((p) => p.id)).toEqual(["a", "c", "d", "k"]);
  });

  it("a lab step survives opening its example, and leaving forgets it", () => {
    const lab = { labId: "holes", stepId: "torsion" };
    const started = run({ type: "toggle", flag: "labsOpen", value: true }, { type: "labStep", lab },
      { type: "openRequest", domainId: "graph", inputs: {}, deletedSurfaceNodes: [] });
    expect(started.lab).toEqual(lab);
    expect(started.ui.labsOpen).toBe(false);
    expect(workbenchReducer(started, { type: "labStep", lab: null }).lab).toBeNull();
  });

  it("toggles flags, or sets them", () => {
    const opened = run({ type: "toggle", flag: "presentation" });
    expect(opened.ui.presentation).toBe(true);
    expect(workbenchReducer(opened, { type: "toggle", flag: "presentation", value: true }).ui.presentation).toBe(true);
    expect(workbenchReducer(opened, { type: "toggle", flag: "presentation" }).ui.presentation).toBe(false);
  });
});

describe("helpers", () => {
  it("cuts edges in either orientation", () => {
    expect(edgesAfterCut([[0, 1], ["a", "b"]], "b", "a")).toEqual([[0, 1]]);
    expect(edgesAfterCut([[0, 1]], "1", "0")).toBeNull();
  });

  it("maps renderer kinds to result slots, generic ones to one shared slot", () => {
    expect(slotFor("knot-3d")).toBe("knot-3d");
    expect(slotFor("invariants-table")).toBe("generic");
  });
});

describe("the computation on screen", () => {
  const computation: Computation = {
    domainId: "tda",
    body: { shape: "noisy_circle" },
    provenance: { algorithm: "sampling", exactness: "heuristic", seed: 7 },
  };
  const done = { type: "computeSucceeded", slot: "point-cloud", result: {}, computation, ledger: "TDA", now: 1 } as const;

  it("is what is saved: gone when its result is, kept through a failed recomputation", () => {
    expect(run(done).computation).toBe(computation);
    expect(run(done, { type: "computeStarted", slot: "point-cloud" }).computation).toBeNull();
    expect(run(done, { type: "selectDomain", domainId: "graph" }).computation).toBeNull();
    expect(run(done, { type: "streamStarted", total: 5 }).computation).toBeNull();
    const kept = run(done, { type: "computeStarted", slot: "point-cloud", keep: true }, { type: "computeFailed", failure: { message: "x", status: 0 } });
    expect(kept.computation).toBe(computation);
  });

  it("a stopped stream is no computation, a finished one is", () => {
    expect(run({ type: "streamStarted", total: 5 }, { type: "streamFinished", now: 1 }).computation).toBeNull();
    expect(run({ type: "streamStarted", total: 5 }, { type: "streamFinished", computation, now: 1 }).computation).toBe(computation);
  });

  it("is replayed with the seed the server drew", () => {
    expect(replayRequest(computation)).toEqual({ shape: "noisy_circle", seed: 7 });
    expect(replayRequest({ ...computation, provenance: { algorithm: "a", exactness: "exact", seed: 0 } })).toHaveProperty("seed", 0);
    expect(replayRequest({ ...computation, provenance: null })).toBe(computation.body);
  });

  it("is labelled by its origin and its cuts", () => {
    let state = run({ type: "computeSucceeded", slot: "graph-3d", result: graphResult([[0, 1], [1, 2], [2, 3]]), ledger: "Origin: P_4", now: 1 });
    expect(computationLabel(state)).toBe("Origin: P_4");
    state = workbenchReducer(state, { type: "edgeCut", source: "0", target: "1", now: 2 });
    expect(computationLabel(state)).toBe("Origin: P_4 · 1 cut");
  });

  it("opening a request selects its domain, shows its input and clears the old result", () => {
    const state = run(done, {
      type: "openRequest", domainId: "surface", inputs: { knot: { formula: "T_7_2" } }, deletedSurfaceNodes: [4], viewMode: "saliency",
    });
    expect(state).toMatchObject({ domainId: "surface", results: {}, computation: null, deletedSurfaceNodes: [4], ui: { viewMode: "saliency" } });
    expect(state.inputs.knot.formula).toBe("T_7_2");
    // Computing it keeps the cut vertices.
    expect(workbenchReducer(state, { type: "computeStarted", slot: "surface-mesh", keep: true }).deletedSurfaceNodes).toEqual([4]);
  });
});
