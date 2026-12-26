import { describe, expect, it } from "vitest";

import { initialState, type WorkbenchState } from "@/state/workbench";
import { PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";
import { endpointOf, featureFor, FEATURES, GENERIC_FEATURE, graphRequestBody, seedFrom, surfaceRequestBody } from "./registry";

const withInputs = (patch: Partial<WorkbenchState["inputs"]>): WorkbenchState => ({
  ...initialState,
  inputs: { ...initialState.inputs, ...patch },
});

describe("renderer registry", () => {
  it("has a feature for every bespoke renderer and falls back to the generic one", () => {
    for (const kind of ["graph-3d", "surface-mesh", "knot-3d", "circuit-dag", "isosurface", "dataset", "point-cloud", "graph-pair"] as const) {
      expect(FEATURES[kind]).toBeDefined();
    }
    expect(featureFor("invariants-table")).toBe(GENERIC_FEATURE);
  });

  it("builds graph requests from each input mode", () => {
    const graph = initialState.inputs.graph;
    expect(graphRequestBody(withInputs({ graph: { ...graph, mode: "formula", formula: " C_6 " } }).inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: "formula", raw_data: "C_6" });
    expect(graphRequestBody(withInputs({ graph: { ...graph, mode: "paste", pasted: "0 1" } }).inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: "edge_list", raw_data: "0 1" });
    // Nothing pasted: the domain's own example.
    expect(graphRequestBody(initialState.inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: PLACEHOLDER_DOMAIN.defaultInputType, raw_data: PLACEHOLDER_DOMAIN.defaultRawData });
    expect(() => graphRequestBody(withInputs({ graph: { ...graph, mode: "upload", file: "" } }).inputs, PLACEHOLDER_DOMAIN))
      .toThrow(/No file loaded/);
    expect(() => graphRequestBody(withInputs({ graph: { ...graph, mode: "formula", formula: "  " } }).inputs, PLACEHOLDER_DOMAIN))
      .toThrow(/Formula is empty/);
    expect(() => graphRequestBody(withInputs({ graph: { ...graph, mode: "draw" } }).inputs, PLACEHOLDER_DOMAIN))
      .toThrow(/canvas is empty/);
  });

  it("explains what is missing instead of sending an empty formula", () => {
    const state = withInputs({ knot: { formula: "" } });
    expect(() => FEATURES["knot-3d"]!.request(state, PLACEHOLDER_DOMAIN)).toThrow(/Trefoil/);
  });

  it("sends the cut vertices and the custom surface's expressions", () => {
    const surface = { ...initialState.inputs.surface, shape: "Custom" as const, uMax: "oops" };
    const body = surfaceRequestBody({ ...withInputs({ surface }), deletedSurfaceNodes: [3, 9] });
    expect(body).toMatchObject({ shape: "Custom", deleted_nodes: [3, 9], expr_x: surface.exprX, u_max: 6.283 });
    expect(surfaceRequestBody(initialState)).not.toHaveProperty("deleted_nodes");
  });

  it("unwraps the batch response into its rows", () => {
    const request = FEATURES.dataset!.request(withInputs({ batch: { samples: 40, seed: "" } }), PLACEHOLDER_DOMAIN);
    expect(request.body).toEqual({ num_samples: 40 });
    expect(FEATURES.dataset!.transform!({ data: [1, 2] })).toEqual([1, 2]);
    expect(FEATURES.dataset!.action(withInputs({ batch: { samples: 40, seed: "" } }).inputs)).toContain("40");
  });

  it("restores the inputs of every request it can build", () => {
    const { graph, surface, tda } = initialState.inputs;
    const cases: [keyof typeof FEATURES, Partial<WorkbenchState["inputs"]>][] = [
      ["graph-3d", { graph: { ...graph, mode: "formula", formula: "C_6" } }],
      ["graph-3d", { graph: { ...graph, mode: "paste", pasted: "0 1\n1 2" } }],
      ["graph-3d", { graph: { ...graph, mode: "upload", file: '{"edges": []}' } }],
      ["graph-3d", { graph: { ...graph, mode: "draw", drawing: { vertices: [{ id: 0, x: 40, y: 50 }, { id: 1, x: 90, y: 60 }], edges: [[0, 1]] } } }],
      ["surface-mesh", { surface: { ...surface, shape: "Torus", deformation: "ripple" } }],
      ["surface-mesh", { surface: { ...surface, shape: "Custom", exprX: "u", uMin: "1", vMax: "2.5" } }],
      ["knot-3d", { knot: { formula: "T_5_2" } }],
      ["circuit-dag", { circuit: { formula: "a & b" } }],
      ["isosurface", { variety: { formula: "x + y" } }],
      ["dataset", { batch: { samples: 60, seed: "12" } }],
      ["point-cloud", { tda: { ...tda, shape: "random_noise", numPoints: 80, noiseLevel: 0, seed: "0" } }],
      ["graph-pair", { isomorphism: { formula1: "K_3", formula2: "C_3" } }],
    ];
    for (const [kind, inputs] of cases) {
      const feature = FEATURES[kind]!;
      const before = withInputs(inputs);
      const { body } = feature.request(before, PLACEHOLDER_DOMAIN);
      const restored = feature.restore(body, initialState.inputs);
      const after = { ...before, inputs: { ...initialState.inputs, ...restored } };
      expect(feature.request(after, PLACEHOLDER_DOMAIN).body).toEqual(body);
    }
    expect(GENERIC_FEATURE.restore({ raw_data: "C_7" }, initialState.inputs)).toEqual({ generic: { raw_data: "C_7" } });
  });

  it("restores nonsense from a link into valid inputs", () => {
    const nonsense = new Proxy({}, { get: () => ({ evil: true }) });
    for (const feature of Object.values(FEATURES)) {
      const [inputs] = Object.values(feature.restore(nonsense, initialState.inputs));
      for (const value of Object.values(inputs as object)) {
        if (value !== initialState.inputs.graph.drawing) expect(["string", "number"]).toContain(typeof value);
      }
    }
  });

  it("reads seeds, and explains bad ones", () => {
    expect(seedFrom("")).toEqual({});
    expect(seedFrom(" 42 ")).toEqual({ seed: 42 });
    expect(seedFrom(String(Number.MAX_SAFE_INTEGER))).toEqual({ seed: Number.MAX_SAFE_INTEGER });
    for (const bad of ["-1", "1.5", "abc", "1e3", "9007199254740992"]) expect(() => seedFrom(bad)).toThrow(/whole number/);
  });

  it("generic domains post their form and need their manifest", () => {
    const domain = { ...PLACEHOLDER_DOMAIN, id: "polynomials", renderer: "invariants-table" } as Domain;
    expect(() => GENERIC_FEATURE.request(initialState, domain)).toThrow(/manifest/);
    const withManifest = { ...domain, manifest: { endpoint: "/api/v1/domains/polynomials" } } as unknown as Domain;
    const state = withInputs({ generic: { raw_data: "C_7" } });
    expect(GENERIC_FEATURE.request(state, withManifest).body).toEqual({ raw_data: "C_7" });
    expect(endpointOf(withManifest)).toBe("/api/v1/domains/polynomials");
    expect(endpointOf(domain)).toBe("/api/v1/domains/polynomials");
  });
});
